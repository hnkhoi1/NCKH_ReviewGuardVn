"""Small compatibility boundary for the existing SQLite repository queries."""
import os
import re
from contextlib import contextmanager

COLUMNS = {
 'annotators':'name', 'reviews':'id,version,doc', 'runs':'id,snapshot,result',
 'collection_shops':'id,identity', 'collection_products':'id,identity,seller_id,name,source_url,platform',
 'product_images':'product_id,path', 'media_uploads':'path,actor,draft,role',
 'media_drafts':'draft,review_id', 'deleted_reviews':'id,actor,deleted_at',
}

class Row(dict):
    def __getitem__(self,key):
        return list(self.values())[key] if isinstance(key,int) else super().__getitem__(key)

class Result:
    def __init__(self,cursor,lastrowid=None):self.cursor,self.lastrowid=cursor,lastrowid
    def fetchone(self):
        value=self.cursor.fetchone()
        return Row(value) if value is not None else None
    def fetchall(self):return [Row(value) for value in self.cursor.fetchall()]
    def __iter__(self):return iter(self.fetchall())

class PostgresConnection:
    postgres=True
    def __init__(self,connection):self.connection=connection
    def execute(self,sql,params=None):
        if sql=='BEGIN IMMEDIATE':
            # All writers share this transaction-scoped lock, including image dedup.
            return Result(self.connection.execute('SELECT pg_advisory_xact_lock(82401927)'))
        ignore='INSERT OR IGNORE' in sql
        replace='INSERT OR REPLACE' in sql
        sql=sql.replace('INSERT OR IGNORE','INSERT').replace('INSERT OR REPLACE','INSERT')
        for table,columns in COLUMNS.items():
            sql=re.sub(r'\bINSERT INTO '+table+r'\s+VALUES',f'INSERT INTO {table}({columns}) VALUES',sql)
        sql=sql.replace('?', '%s')
        if isinstance(params,dict):sql=re.sub(r':([a-zA-Z_][a-zA-Z_0-9]*)',r'%(\1)s',sql)
        if ignore:sql+=' ON CONFLICT DO NOTHING'
        if replace:
            if not sql.startswith('INSERT INTO reviews('):raise ValueError('Unsupported upsert')
            sql+=' ON CONFLICT(id) DO UPDATE SET version=EXCLUDED.version,doc=EXCLUDED.doc'
        numbered=sql.startswith(('INSERT INTO media_products(', 'INSERT INTO media_reviews('))
        if numbered:sql+=' RETURNING number'
        cursor=self.connection.execute(sql,params)
        number=cursor.fetchone()['number'] if numbered else None
        return Result(cursor,number)
    def executescript(self,script):
        # PostgreSQL DDL is managed explicitly using sql/neon_schema.sql.
        pass
    def commit(self):self.connection.commit()

@contextmanager
def connect_postgres():
    import psycopg
    from psycopg.rows import dict_row
    with psycopg.connect(os.environ['DATABASE_URL'],row_factory=dict_row,connect_timeout=15) as connection:
        yield PostgresConnection(connection)
