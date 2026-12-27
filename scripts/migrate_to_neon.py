"""Copy a local SQLite collection and referenced media to an EMPTY Neon schema."""
import argparse
import json
import os
import sqlite3
from pathlib import Path
from reviewguard.src_data.postgres import connect_postgres
from reviewguard.src_data import object_storage

TABLES=['annotators','collection_shops','collection_products','reviews','history','deleted_reviews','runs',
        'media_products','media_reviews','media_uploads','media_drafts','product_images']

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-db',type=Path,required=True)
    parser.add_argument('--source-root',type=Path,required=True)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    root=args.source_root.resolve()
    with sqlite3.connect(args.source_db.resolve().as_uri()+'?mode=ro',uri=True) as source:
        source.row_factory=sqlite3.Row
        available={r[0] for r in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        records={table:[dict(r) for r in source.execute('SELECT * FROM '+table)] if table in available else [] for table in TABLES}
        if not records['annotators'] and 'users' in available:
            records['annotators']=[dict(name=r[0]) for r in source.execute('SELECT name FROM users')]
    paths=set()
    for row in records['reviews']:
        review=json.loads(row['doc'])['review']
        paths.update(review.get('review_image_uris',[]));paths.update(review.get('seller_product_uris',[]))
    paths.update(r['path'] for r in records['product_images'])
    paths.update(r['path'] for r in records['media_uploads'])
    files=[]
    for uri in paths:
        if not uri.startswith('../../'):raise ValueError('Nonlocal media reference; resolve before migration: '+uri)
        path=(root/uri[6:]).resolve()
        if not path.is_relative_to(root) or not path.is_file():raise ValueError('Missing/outside source image: '+uri)
        files.append(path)
    print(json.dumps({'rows':{t:len(r) for t,r in records.items()},'images':len(files),'apply':args.apply}))
    if not args.apply:return
    if not os.getenv('DATABASE_URL') or not object_storage.enabled():raise ValueError('Set Neon database/storage environment variables first.')
    with connect_postgres() as target:
        target.execute('BEGIN IMMEDIATE')
        if any(target.execute('SELECT 1 FROM '+t+' LIMIT 1').fetchone() for t in TABLES):
            raise ValueError('Destination is not empty; refusing to overwrite existing data.')
        for path in files:
            if object_storage.exists(root,path):
                body=object_storage.client().get_object(Bucket=os.environ['STORAGE_BUCKET'],Key=object_storage.key(root,path))['Body']
                try:
                    if body.read()!=path.read_bytes():raise ValueError('Storage key already contains different content: '+path.name)
                finally:body.close()
            else:object_storage.persist(root,path)
        for table,rows in records.items():
            for row in rows:
                columns=list(row)
                target.execute('INSERT INTO '+table+'('+','.join(columns)+') VALUES('+','.join('?' for _ in columns)+')',tuple(row.values()))
        for table,column in [('history','seq'),('media_products','number'),('media_reviews','number')]:
            target.connection.execute(f"SELECT setval(pg_get_serial_sequence('{table}','{column}'),COALESCE(MAX({column}),1),COUNT(*)>0) FROM {table}")
    print('Migration committed; local source unchanged. Start the web service now.')

if __name__=='__main__':main()
