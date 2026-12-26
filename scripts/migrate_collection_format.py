"""Migrate existing local collection identities and CSV columns without guessing damaged text."""
from __future__ import annotations
import json
from pathlib import Path
import serve_annotation as server
from reviewguard.src_data.collection_store import canonical_csv_rows, collection_csv, product_fields, resolve_product, write_atomic
from reviewguard.src_data.annotation_import import import_rows


def migrate():
    server.initialize()
    path=server.ROOT/'data/raw/self_collected_merged.csv'
    original=path.read_text(encoding='utf-8-sig') if path.exists() else ''
    records=canonical_csv_rows(path)
    with server.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        def assign(record):
            pid=record.get('product_id')
            existing=c.execute('SELECT * FROM collection_products WHERE id=?',(pid,)).fetchone()
            if existing:
                record.update(product_fields(dict(existing)))
                return
            url=record.get('source_url')
            if not url:
                seller=str(record.get('seller_id') or '')
                if record.get('platform')!='shopee' or not str(pid or '').isdigit() or not seller.isdigit():
                    raise ValueError('Không đủ nguồn để xác định sản phẩm; chưa đổi mã.')
                url=f'https://shopee.vn/product/{seller}/{pid}'
            product=resolve_product(c,source_url=url,name=record.get('product_name') or '')
            record.update(product_fields(product))
        for record in records:
            assign(record)
        for doc in server.all_reviews(c):
            version=doc.pop('version')
            before=json.loads(json.dumps(doc))
            assign(doc['review'])
            if doc!=before:
                c.execute('UPDATE reviews SET version=?,doc=? WHERE id=?',(version+1,json.dumps(doc,ensure_ascii=False),doc['id']))
                server.audit(c,'local_operator','internal_product_ids',doc['id'],{'before':before,'after':doc,'version':version+1})
        result=import_rows(records)
        errors=[issue.message for issue in result.issues if issue.severity=='error']
        if errors:raise ValueError(errors)
        server.audit(c,'local_operator','collection_csv_migration',path.name,{'previous_csv':original,'rows':len(records),'annotations':len(result.annotations),'note':'Lost question-mark characters are not guessed.'})
        write_atomic(path,collection_csv(records))
    print(json.dumps({'csv_reviews':len(records),'annotations_preserved':len(result.annotations),'encoding':'UTF-8 BOM'}))


if __name__=='__main__':migrate()
