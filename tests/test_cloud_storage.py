import io
from pathlib import Path
from reviewguard.src_data.postgres import PostgresConnection
from reviewguard.src_data import object_storage

class Cursor:
    def fetchone(self):return {'number':4}
    def fetchall(self):return [{'name':'người_1'}]

class Connection:
    def __init__(self):self.calls=[]
    def execute(self,sql,params=None):self.calls.append((sql,params));return Cursor()

def test_postgres_query_boundary():
    raw=Connection();c=PostgresConnection(raw)
    c.execute('BEGIN IMMEDIATE')
    assert 'pg_advisory_xact_lock' in raw.calls[-1][0]
    c.execute('INSERT OR IGNORE INTO annotators VALUES(?)',('người_1',))
    assert raw.calls[-1]==('INSERT INTO annotators(name) VALUES(%s) ON CONFLICT DO NOTHING',('người_1',))
    c.execute('INSERT OR REPLACE INTO reviews VALUES(?,?,?)',('cus-1-1',1,'{}'))
    assert 'ON CONFLICT(id) DO UPDATE' in raw.calls[-1][0]
    assert c.execute('INSERT INTO media_reviews(review_id) VALUES(?)',('pending',)).lastrowid==4
    c.execute('INSERT INTO collection_products VALUES (:id,:identity,:seller_id,:name,:source_url,:platform)',{'id':'1'})
    assert '%(id)s' in raw.calls[-1][0]
    assert c.execute('SELECT name FROM annotators').fetchall()[0][0]=='người_1'

def test_object_storage_recovers_cache_and_removes_temp(tmp_path,monkeypatch):
    class FakeS3:
        def __init__(self):self.objects={}
        def put_object(self,**kwargs):self.objects[kwargs['Key']]=kwargs['Body']
        def get_object(self,**kwargs):return {'Body':io.BytesIO(self.objects[kwargs['Key']])}
        def delete_object(self,**kwargs):del self.objects[kwargs['Key']]
        def head_object(self,**kwargs):assert kwargs['Key'] in self.objects
    fake=FakeS3()
    monkeypatch.setenv('STORAGE_BUCKET','test-only')
    monkeypatch.setattr(object_storage,'client',lambda:fake)
    path=tmp_path/'product_img/product-1.png';path.parent.mkdir();path.write_bytes(b'image')
    object_storage.persist(tmp_path,path)
    path.unlink()
    assert object_storage.exists(tmp_path,path)
    object_storage.ensure_local(tmp_path,path)
    assert path.read_bytes()==b'image'
    object_storage.remove(tmp_path,path)
    assert not path.exists() and not fake.objects
