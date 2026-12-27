"""Integration checks for shared annotation, audit, group evidence and CSV compatibility."""
import importlib.util
import io
import json
import threading
import urllib.request
import urllib.error
import http.cookiejar
from pathlib import Path

import pytest
from reviewguard.src_data.annotation_import import read_annotation_file, import_rows

spec = importlib.util.spec_from_file_location('shared_server', Path(__file__).parents[1] / 'scripts/serve_annotation.py')
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(server, 'DB', tmp_path / 'test.sqlite3')
    monkeypatch.setattr(server, 'ROOT', tmp_path)
    (tmp_path / 'data/raw').mkdir(parents=True)
    (tmp_path / 'app/collection').mkdir(parents=True)
    for name in ['shared.template']:
        page = Path(__file__).parents[1] / 'app/collection' / name
        (tmp_path / 'app/collection' / name).write_bytes(page.read_bytes())
    server.initialize()
    with server.connect() as c:
        c.execute('DELETE FROM annotators')
        c.executemany('INSERT INTO annotators VALUES(?)', [('alice',),('bob',)])
    httpd = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    class Client:
        def __init__(self):
            self.csrf = ''
            self.actor = ''
            self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        def upload(self, draft, role='product', color='blue'):
            from PIL import Image
            image = io.BytesIO()
            Image.new('RGB',(12,12),color).save(image,format='PNG')
            status, result = self.call('/api/image?role='+role+'&draft='+draft,image.getvalue(),raw=True)
            assert status == 200, result
            return result['path']
        def call(self, path, body=None, raw=False):
            # Existing flow tests provide a product image unless explicitly testing absence.
            if path == '/api/review' and 'seller_product_uris' not in body['review'] and self.csrf != 'invalid':
                import copy
                body=copy.deepcopy(body)
                body['review']['seller_product_uris'] = [self.upload(body['id'])] if 'version' not in body else []
            data = body if raw else json.dumps(body).encode() if body is not None else None
            req = urllib.request.Request(f'http://127.0.0.1:{httpd.server_port}' + path, data=data,
                headers={'Content-Type': 'application/octet-stream' if raw else 'application/json', 'X-CSRF-Token': self.csrf, 'X-Annotator': self.actor})
            try:
                with self.opener.open(req) as r: return r.status, json.load(r)
            except urllib.error.HTTPError as e: return e.code, json.load(e)
        def select(self, name):
            self.actor = name
            status, data = self.call('/api/me')
            assert status == 200
            self.csrf = data['csrf']
        def page(self, path='/'):
            with self.opener.open(f'http://127.0.0.1:{httpd.server_port}'+path) as r:
                return r.read().decode('utf-8')
        def image(self, uri):
            with self.opener.open(f'http://127.0.0.1:{httpd.server_port}/media/'+uri.removeprefix('../../')) as r:
                return r.read()
        def xlsx(self):
            req=urllib.request.Request(f'http://127.0.0.1:{httpd.server_port}/api/export-xlsx',data=b'{}',headers={'Content-Type':'application/json','X-CSRF-Token':self.csrf,'X-Annotator':self.actor})
            with self.opener.open(req) as response:
                return dict(response.headers),response.read()
    try:
        yield Client, tmp_path
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join()


def new_review(i, **extra):
    return {'id': f'cus-{i+1}-1', 'product_url':'https://shopee.vn/product/456/123', 'product_name':'Áo khoác da', 'review': {'review_text': 'Sản phẩm rất tốt, áo khoác đẹp và vừa vặn.', 'platform': 'shopee', 'product_id': '123', 'seller_id': '456', 'posted_at': f'2026-12-01T0{i}:00:00+07:00', 'star_rating': 5}, 'main_label': 'trustworthy', 'sub_labels': [], 'confidence': .8, 'notes': 'Đã xem nguồn', **extra}


def test_server_assigns_unique_stable_product_ids(app):
    Client, _ = app
    a=Client();a.select('alice')
    assert a.call('/api/review',new_review(0))[0]==200
    first=a.call('/api/reviews')[1][0]['review']
    assert first['product_id'].isdigit() and len(first['product_id'])==10
    assert first['seller_id'].isdigit() and len(first['seller_id'])==10
    assert first['product_id']!='123' and first['seller_id']!='456'
    assert a.call('/api/review',new_review(1,product_url='https://shopee.vn/ao-khoac-i.456.123?tracking=abc'))[0]==200
    assert a.call('/api/review',new_review(2,product_url='https://shopee.vn/product/456/999'))[0]==200
    assert a.call('/api/review',new_review(3,existing_product_id=first['product_id'],product_url=''))[0]==200
    reviews=[d['review'] for d in a.call('/api/reviews')[1]]
    assert reviews[0]['product_id']==reviews[1]['product_id']==reviews[3]['product_id']
    assert reviews[2]['product_id']!=first['product_id']
    assert len({r['seller_id'] for r in reviews})==1
    assert len(a.call('/api/products')[1])==2
    edited=new_review(0,version=1,existing_product_id=reviews[2]['product_id'])
    assert a.call('/api/review',edited)[0]==200
    assert a.call('/api/reviews')[1][0]['review']['product_id']==first['product_id']
    assert a.call('/api/review',new_review(4,product_url=''))[0]==400
    assert a.call('/api/review',new_review(4,existing_product_id='missing'))[0]==400


def test_collect_without_manual_shop_product_or_platform(app):
    Client, _ = app
    client = Client()
    client.select('alice')
    payload = new_review(0)
    for key in ('product_id', 'seller_id', 'platform'):
        payload['review'].pop(key)
    status, result = client.call('/api/review', payload)
    assert status == 200, result
    first = client.call('/api/reviews')[1][0]['review']
    assert first['platform'] == 'shopee'
    assert first['product_id'].isdigit() and first['seller_id'].isdigit()
    payload['id'] = 'rv-test-existing-product'
    payload['existing_product_id'] = first['product_id']
    payload.pop('product_url')
    payload.pop('product_name')
    status, result = client.call('/api/review', payload)
    assert status == 200, result
    reviews = client.call('/api/reviews')[1]
    assert len(reviews) == 2
    assert all(d['review']['product_id'] == first['product_id'] for d in reviews)
    assert all(d['review']['seller_id'] == first['seller_id'] for d in reviews)


def test_wide_utf8_export_preserves_old_rows_and_two_labels(app):
    from reviewguard.src_data.collection_store import collection_csv, write_atomic
    Client, root=app
    path=root/'data/raw/self_collected_merged.csv'
    write_atomic(path,collection_csv([dict(review_id='legacy',review_text='R?t đẹp — cần đối chiếu nguồn',platform='shopee',main_label='uncertain',annotator_id='old')]))
    a,b=Client(),Client();a.select('alice');b.select('bob')
    data=new_review(0)
    text='Áo khoác đẹp, đường may chắc chắn.\nMàu đen đúng mô tả 😀'
    data['review']['review_text']=text
    assert a.call('/api/review',data)[0]==200
    assert b.call('/api/annotate',dict(id='cus-1-1',version=1,main_label='suspicious',sub_labels=['media_product_mismatch'],confidence=0,notes='Ảnh không khớp'))[0]==200
    assert b.call('/api/finalize',dict(id='cus-1-1',version=2,main_label='trustworthy',sub_labels=[],confidence=.9,verified=True,notes='Đã đối chiếu lại nguồn'))[0]==200
    status,out=a.call('/api/export',{})
    assert status==200
    assert path.read_bytes().startswith(b'\xef\xbb\xbf')
    rows=read_annotation_file(path)
    assert len(rows)==2
    row=next(r for r in rows if r['Mã đánh giá']=='cus-1-1')
    assert row['Văn bản đánh giá đã xác nhận']==text
    assert row['Nhãn chính']=='trustworthy'
    assert row['Nhãn chính người thứ hai']=='suspicious'
    assert row['Nhãn phụ người thứ hai']=='media_product_mismatch'
    assert row['Nhãn cuối sau phân xử']=='trustworthy'
    assert row['Mã người gán nhãn thứ hai']=='bob'
    assert row['Độ tự tin người thứ hai (0–1)']=='0.0'
    imported=import_rows(rows)
    assert not [i for i in imported.issues if i.severity=='error']
    assert len(imported.reviews)==2 and len(imported.annotations)==3
    assert any(r.review_text_raw.startswith('R?t') for r in imported.reviews)
    assert a.call('/api/export',{})[1]['path']==out['path']
    assert len(read_annotation_file(path))==2


def test_catalog_retries_random_collision(tmp_path,monkeypatch):
    from reviewguard.src_data import collection_store as store
    monkeypatch.setattr(server,'DB',tmp_path/'ids.sqlite3')
    server.initialize()
    values=iter([1,1,1,2]) # shop; first product; collision; retry
    monkeypatch.setattr(store.secrets,'randbelow',lambda n:next(values))
    with server.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        first=store.resolve_product(c,source_url='https://shopee.vn/product/1/1')
        second=store.resolve_product(c,source_url='https://shopee.vn/product/1/2')
        assert first['id']!=second['id']


def test_migration_preserves_existing_text_labels_and_groups(app,monkeypatch):
    import csv
    import sys
    from reviewguard.src_data.collection_store import canonical_csv_rows
    Client, root=app
    path=root/'data/raw/self_collected_merged.csv'
    with path.open('w',encoding='utf-8-sig',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=['Mã đánh giá','Sàn thương mại điện tử','Mã sản phẩm','Mã shop/người bán','Văn bản đánh giá đã xác nhận','Nhãn chính','Nhãn phụ','Mã người gán nhãn'])
        writer.writeheader()
        for index in range(2):
            writer.writerow({'Mã đánh giá':f'old-{index}','Sàn thương mại điện tử':'shopee','Mã sản phẩm':'123','Mã shop/người bán':'456','Văn bản đánh giá đã xác nhận':'R?t đẹp\nGiữ nguyên dấu đã mất','Nhãn chính':'suspicious','Nhãn phụ':'poor_content','Mã người gán nhãn':'legacy'})
    monkeypatch.setitem(sys.modules,'serve_annotation',server)
    spec=importlib.util.spec_from_file_location('migration',Path(__file__).parents[1]/'scripts/migrate_collection_format.py')
    migration=importlib.util.module_from_spec(spec);spec.loader.exec_module(migration)
    migration.migrate()
    first=canonical_csv_rows(path)
    assert len(first)==2
    assert first[0]['product_id']==first[1]['product_id']!='123'
    assert first[0]['review_text']=='R?t đẹp\nGiữ nguyên dấu đã mất'
    assert first[0]['main_label']=='suspicious' and first[0]['annotator_id']=='legacy'
    assert first[0]['source_url']=='https://shopee.vn/product/456/123'
    migration.migrate()
    assert canonical_csv_rows(path)==first
    with server.connect() as c:
        assert c.execute('SELECT COUNT(*) FROM collection_products').fetchone()[0]==1
        assert c.execute('SELECT COUNT(*) FROM annotators').fetchone()[0]==2


def test_locked_csv_keeps_original_and_removes_temporary_file(tmp_path,monkeypatch):
    from reviewguard.src_data import collection_store as store
    path=tmp_path/'collection.csv'
    path.write_text('nội dung cũ',encoding='utf-8')
    def blocked(*args):raise PermissionError('locked')
    monkeypatch.setattr(store.os,'replace',blocked)
    with pytest.raises(ValueError,match='đóng file'):
        store.write_atomic(path,'nội dung mới')
    assert path.read_text(encoding='utf-8')=='nội dung cũ'
    assert list(tmp_path.iterdir())==[path]


def test_xlsx_download_keeps_unicode_two_annotations_final_and_legacy(app):
    from openpyxl import load_workbook
    from reviewguard.src_data.collection_store import collection_csv,write_atomic
    Client,root=app
    anonymous=Client()
    assert anonymous.call('/api/export-xlsx',{})[0]==403
    a,b=Client(),Client();a.select('alice');b.select('bob')
    source=root/'data/raw/self_collected_merged.csv'
    write_atomic(source,collection_csv([dict(review_id='old',product_id='001234567890123456789',review_text='Đánh giá cũ còn lưu trong CSV.',main_label='uncertain',annotator_id='legacy')]))
    before=source.read_bytes()
    payload=new_review(0)
    review_text='=Áo khoác đẹp, đường may chắc chắn.\nMàu đen đúng mô tả — rất hài lòng 😀'
    payload['review']['review_text']=review_text
    assert a.call('/api/review',payload)[0]==200
    assert b.call('/api/annotate',dict(id='cus-1-1',version=1,main_label='suspicious',sub_labels=['media_product_mismatch','off_topic'],confidence=0,notes='Ảnh không khớp màu áo.'))[0]==200
    assert b.call('/api/finalize',dict(id='cus-1-1',version=2,main_label='trustworthy',sub_labels=[],confidence=.9,verified=True,notes='Đã kiểm tra lại: khác ánh sáng.'))[0]==200
    headers,content=a.xlsx()
    assert headers['Content-Type']=='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    assert 'attachment' in headers['Content-Disposition'] and '.xlsx' in headers['Content-Disposition']
    workbook=load_workbook(io.BytesIO(content),data_only=False)
    sheet=workbook['reviews']; rows=list(sheet.values); names=rows[0]
    records=[dict(zip(names,row)) for row in rows[1:]]
    assert len(records)==2
    legacy=next(r for r in records if r['Mã đánh giá']=='old')
    assert legacy['Mã sản phẩm nội bộ']=='001234567890123456789'
    current=next(r for r in records if r['Mã đánh giá']=='cus-1-1')
    assert current['Văn bản đánh giá đã xác nhận']==review_text
    assert current['Nhãn chính']=='trustworthy' and current['Mã người gán nhãn']=='alice'
    assert current['Nhãn chính người thứ hai']=='suspicious' and current['Mã người gán nhãn thứ hai']=='bob'
    assert current['Nhãn phụ người thứ hai']=='media_product_mismatch;off_topic'
    assert current['Độ tự tin người thứ hai (0–1)']==0
    assert current['Nhãn cuối sau phân xử']=='trustworthy'
    assert current['Mã người phân xử']=='bob'
    assert current['Ghi chú phân xử']=='Đã kiểm tra lại: khác ánh sáng.'
    assert not any(cell.data_type=='f' for row in sheet for cell in row)
    assert sheet.freeze_panes=='A2' and sheet.auto_filter.ref
    workbook.close()
    target=root/'download.xlsx'; target.write_bytes(content)
    result=import_rows(read_annotation_file(target))
    assert not [issue for issue in result.issues if issue.severity=='error']
    assert len(result.reviews)==2 and len(result.annotations)==3 and len(result.adjudications)==1
    assert source.read_bytes()==before
    a.csrf='invalid'
    assert a.call('/api/export-xlsx',{})[0]==403


def test_xlsx_empty_and_long_cell_are_explicit():
    from openpyxl import load_workbook
    from reviewguard.src_data.collection_store import collection_xlsx,EXPORT_HEADERS
    workbook=load_workbook(io.BytesIO(collection_xlsx([])))
    assert workbook['reviews'].max_row==1
    assert workbook['reviews'].max_column==len(EXPORT_HEADERS)
    workbook.close()
    with pytest.raises(ValueError,match='giới hạn'):
        collection_xlsx([dict(review_id='long',review_text='a'*32768)])


def test_shared_flow_and_export(app):
    Client, root = app
    a, b, anonymous = Client(), Client(), Client()
    assert 'id="workspace"' in anonymous.page()
    assert anonymous.call('/api/reviews')[0] == 200
    a.select('alice'); b.select('bob')
    assert 'id="workspace"' in a.page()
    for i in range(3): assert a.call('/api/review', new_review(i))[0] == 200
    assert len(b.call('/api/reviews')[1]) == 3
    assert b.call('/api/review', new_review(0, version=1))[0] == 403
    decision = dict(id='cus-1-1', version=1, main_label='suspicious', sub_labels=['spam_advertising'], confidence=.9, notes='Đã đối chiếu nguồn', verified=True)
    assert a.call('/api/finalize', decision)[0] == 403
    assert b.call('/api/finalize', dict(decision, verified=False))[0] == 400
    assert b.call('/api/annotate', dict(decision, confidence=1.5))[0] == 400
    assert b.call('/api/finalize', decision)[0] == 200
    assert b.call('/api/annotate', decision)[0] == 409
    records = a.call('/api/reviews')[1]
    assert records[0]['annotations']['alice']['label']['main_label'] == 'trustworthy'
    assert records[0]['final']['label']['main_label'] == 'suspicious'
    before = records
    status, run = a.call('/api/analyze', {})
    assert status == 200
    assert {g['kind'] for g in run['result']['groups']} == {'similar_text', 'time_concentration'}
    g = run['result']['groups'][0]
    choice = dict(run_id=run['id'], group_id=g['id'], previous_decision=None, status='suspected', notes='Nội dung trùng; cần kiểm tra nguồn')
    assert b.call('/api/group-decision', choice)[0] == 200
    assert a.call('/api/reviews')[1] == before  # Group adjudication never changes individual labels.
    assert a.call('/api/group-decision', choice)[0] == 409
    status, export = b.call('/api/export', {})
    assert status == 200
    imported = import_rows(read_annotation_file(root / export['path']))
    assert not [i for i in imported.issues if i.severity == 'error'], imported.issues
    assert len(imported.reviews) == 3
    assert len(imported.annotations) == 4
    assert len(imported.adjudications) == 1
    assert b.call('/api/reopen', dict(id='cus-1-1', version=2, notes='Kiểm tra lại'))[0] == 200
    assert a.call('/api/group-decision', choice)[0] == 409
    assert len(a.call('/api/history?id=cus-1-1')[1]) == 3
    assert a.call('/api/logout', {})[0] == 404
    assert a.call('/api/reviews')[0] == 200


def test_upload_and_csrf(app):
    from PIL import Image
    Client, root = app
    a = Client(); a.select('alice')
    buf = io.BytesIO(); Image.new('RGB', (8,8), 'blue').save(buf, format='PNG')
    status, out = a.call('/api/image?role=review&draft=upload-test', buf.getvalue(), raw=True)
    assert status == 200
    assert (root / out['path'].removeprefix('../../')).exists()
    assert a.call('/api/image?role=../../', buf.getvalue(), raw=True)[0] == 400
    a.csrf = 'invalid'
    assert a.call('/api/review', new_review(0))[0] == 403


def test_group_scope_missing_dates_and_near_duplicates():
    def doc(i, text, seller='s', date=None):
        return {'id':str(i), 'review':dict(platform='shopee', seller_id=seller, product_id='p', review_text=text, posted_at=date)}
    result = server.analyze([doc(1,'Áo khoác rất đẹp, đường may chắc chắn.'), doc(2,'Áo khoác rất đẹp, đường may rất chắc chắn.'), doc(3,'Áo khoác rất đẹp, đường may chắc chắn.', seller='other')])
    assert len(result['groups']) == 1
    assert result['groups'][0]['members'] == ['1','2']
    assert not result['groups'][0]['evidence']['pairs'][0]['exact']
    with pytest.raises(ValueError): server.analyze([], threshold=.3)

def test_no_login_routes_and_private_files(app):
    Client, _ = app
    user=Client()
    for path in ['/', '/shared.html', '/ReviewGuardVN_NhapNhanh.html', '/arbitrary.HTML']:
        assert 'id="workspace"' in user.page(path)
    for path in ['/login', '/app/collection/shared.template', '/data/interim/annotation_shared.sqlite3']:
        assert user.call(path)[0] == 404
    user.select('alice')
    for path in ['/api/login','/api/logout']:
        assert user.call(path,{})[0] == 404
    user.actor='unknown'
    assert user.call('/api/me')[0] == 400


def test_migrate_legacy_names_without_login(tmp_path, monkeypatch):
    import sqlite3
    monkeypatch.setattr(server,'DB',tmp_path/'legacy.sqlite3')
    with sqlite3.connect(server.DB) as c:
        c.execute('CREATE TABLE users(name TEXT PRIMARY KEY,salt TEXT,hash TEXT,admin INTEGER)')
        c.executemany('INSERT INTO users VALUES(?,?,?,?)',[('old_a','salt','hash',1),('old_b','salt','hash',1)])
        c.execute('CREATE TABLE sessions(token TEXT,name TEXT,csrf TEXT,expires REAL)')
        c.execute("INSERT INTO sessions VALUES('old','old_a','old',9999999999)")
    server.initialize()
    server.initialize()
    with server.connect() as c:
        assert server.annotator_names(c)==['old_a','old_b']
    assert not hasattr(server,'password_hash')
    assert not hasattr(server,'reset_password')


def test_html_files_are_server_launchers():
    folder=Path(__file__).parents[1]/'app/collection'
    for path in folder.rglob('*.html'):
        source=path.read_text(encoding='utf-8-sig')
        assert 'http://127.0.0.1:8765/' in source
        assert '/login' not in source
        assert 'id="workspace"' not in source
        assert 'id="form"' not in source
        assert 'showDirectoryPicker' not in source


def test_direct_ui_two_annotators_no_reasons_and_excel(app, monkeypatch):
    from openpyxl import load_workbook
    Client, _ = app
    a, b = Client(), Client()
    page = a.page()
    assert 'id="workspace"' in page
    assert 'id="notes"' not in page
    assert 'id="export"' not in page
    assert 'id="exportXlsx"' in page
    assert 'id="annotator"' in page
    assert a.call('/login')[0] == 404
    status, me = a.call('/api/me')
    assert status == 200 and 'login_required' not in me
    assert me['annotators'] == ['alice', 'bob']
    a.actor, a.csrf = 'alice', me['csrf']
    b.actor, b.csrf = 'bob', me['csrf']
    payload = new_review(0)
    payload.pop('notes')
    assert a.call('/api/review', payload)[0] == 200
    assert a.call('/api/review', new_review(1))[0] == 200
    assert a.call('/api/review', new_review(2))[0] == 200
    decision = dict(id='cus-1-1',version=1,main_label='trustworthy',sub_labels=[],verified=True)
    assert b.call('/api/annotate', decision)[0] == 200
    assert b.call('/api/finalize', dict(decision,version=2))[0] == 200
    doc = a.call('/api/reviews')[1][0]
    assert set(doc['annotations']) == {'alice','bob'}
    assert doc['final']['label']['notes'] is None
    assert doc['final']['label']['main_label'] == 'trustworthy'
    _, content = b.xlsx()
    workbook = load_workbook(io.BytesIO(content))
    assert workbook.active.max_row == 4
    workbook.close()
    assert b.call('/api/reopen', dict(id='cus-1-1',version=3))[0] == 200
    status, run = a.call('/api/analyze', {})
    assert status == 200 and run['result']['groups']
    g = run['result']['groups'][0]
    assert b.call('/api/group-decision',dict(run_id=run['id'],group_id=g['id'],previous_decision=None,status='uncertain'))[0] == 200
    # A hidden notes field must not clear legacy notes when saving an existing label.
    update = new_review(1, version=1)
    update.pop('notes')
    assert a.call('/api/review',update)[0] == 200
    doc = next(d for d in a.call('/api/reviews')[1] if d['id']=='cus-2-1')
    assert doc['annotations']['alice']['label']['notes'] == 'Đã xem nguồn'
    a.csrf = 'bad-token'
    assert a.call('/api/analyze', {})[0] == 403


def test_direct_mode_starts_without_accounts(app, monkeypatch):
    Client, _ = app
    with server.connect() as c:
        c.execute('DELETE FROM annotators')
    server.initialize()
    client = Client()
    status, me = client.call('/api/me')
    assert status == 200 and me['annotators'] == ['nguoi_1','nguoi_2']
    client.csrf = me['csrf']
    assert client.call('/api/review', new_review(0))[0] == 200
    assert client.call('/api/me')[1]['annotators'] == ['nguoi_1','nguoi_2']


def test_image_names_follow_review_numbers_including_missing_images(app):
    Client, root = app
    a = Client(); a.select('alice')
    first = new_review(0)
    first['review']['seller_product_uris'] = [a.upload(first['id'])]
    first['review']['review_image_uris'] = [a.upload(first['id'],'review'),a.upload(first['id'],'review','red')]
    status, result = a.call('/api/review',first)
    assert status == 200, result
    assert result['id'] == 'cus-1-1'
    docs = a.call('/api/reviews')[1]
    pid = docs[0]['review']['product_id']
    assert docs[0]['review']['review_image_uris'] == ['../../cus_img/cus-1-1.png','../../cus_img/2/cus-1-1.png']
    assert docs[0]['review']['seller_product_uris'] == ['../../product_img/product-1.png']
    second = new_review(1,existing_product_id=pid)
    second['review']['seller_product_uris'] = []  # Reuse the first product's gallery.
    second['review']['review_image_uris'] = [a.upload(second['id'],'review')]
    assert a.call('/api/review',second)[1]['id'] == 'cus-2-1'
    third = new_review(2,product_url='https://shopee.vn/product/456/789')
    third['review']['seller_product_uris'] = [a.upload(third['id'])]
    third['review']['review_image_uris'] = []
    assert a.call('/api/review',third)[1]['id'] == 'cus-3-2'
    server.initialize()  # Restart must not consume numbers for existing records.
    server.initialize()
    pid2 = a.call('/api/reviews')[1][2]['review']['product_id']
    fourth = new_review(3,existing_product_id=pid2)
    fourth['review']['seller_product_uris'] = []
    fourth['review']['review_image_uris'] = [a.upload(fourth['id'],'review')]
    assert a.call('/api/review',fourth)[1]['id'] == 'cus-4-2'
    docs = a.call('/api/reviews')[1]
    assert docs[2]['review']['image_comparison_status'] == 'no_review_image'
    assert docs[2]['review']['image_similarity_score'] is None
    assert docs[3]['review']['review_image_uris'] == ['../../cus_img/cus-4-2.png']
    assert docs[3]['review']['seller_product_uris'] == ['../../product_img/product-2.png']
    assert docs[3]['review']['image_similarity_score'] == 1
    assert not list((root/'cus_img').rglob('cus-3-2.*'))
    for d in docs:
        for field in ['review_image_uris','seller_product_uris']:
            for uri in d['review'][field]:
                assert (root/'data/raw'/uri).is_file()
                assert a.image(uri).startswith(b'\x89PNG')
    # A retry of a saved draft must not create a second review.
    assert a.call('/api/review',third)[0] == 409
    assert len(a.call('/api/reviews')[1]) == 4
    _, data = a.xlsx()
    target = root/'data/raw/export.xlsx';target.write_bytes(data)
    imported = import_rows(read_annotation_file(target))
    assert not [i for i in imported.issues if i.severity=='error']
    assert imported.reviews[3].review_number == 4
    assert imported.reviews[3].product_number == 2


def test_required_product_image_and_rollback_and_upload_binding(app):
    Client, root = app
    a,b = Client(),Client(); a.select('alice');b.select('bob')
    payload=new_review(0)
    payload['review']['seller_product_uris']=[]
    assert a.call('/api/review',payload)[0] == 400
    assert a.call('/api/products')[1] == []
    photo=a.upload(payload['id'])
    payload['review']['seller_product_uris']=[photo]
    assert b.call('/api/review',payload)[0] == 400  # Another person's staged image.
    payload['review']['review_image_uris']=['../../cus_img/not-owned.png']
    assert a.call('/api/review',payload)[0] == 400
    assert not list((root/'product_img').rglob('product-*.png'))
    payload['review']['review_image_uris']=[]
    assert a.call('/api/review',payload)[1]['id'] == 'cus-1-1'
    other=new_review(1,product_url='https://shopee.vn/product/456/789')
    other['review']['seller_product_uris']=['../../product_img/product-1.png']
    assert a.call('/api/review',other)[0] == 400
    from reviewguard.src_data.media_store import local_path
    with pytest.raises(ValueError):local_path(root,'../../cus_img/../../secrets.png')


def test_simultaneous_saves_allocate_unique_numbers(app):
    from concurrent.futures import ThreadPoolExecutor
    Client, _ = app
    a,b=Client(),Client();a.select('alice');b.select('bob')
    one,two=new_review(0),new_review(1)
    one['id'],two['id']='draft-a','draft-b'
    one['review']['seller_product_uris']=[a.upload(one['id'])]
    two['review']['seller_product_uris']=[b.upload(two['id'])]
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(client.call,'/api/review',data) for client,data in [(a,one),(b,two)]]
        results=[future.result() for future in futures]
    assert all(status==200 for status,_ in results), results
    assert {body['id'] for _,body in results} == {'cus-1-1','cus-2-1'}
    docs=a.call('/api/reviews')[1]
    paths=[d['review']['seller_product_uris'][0] for d in docs]
    assert len(set(paths)) == 1
    assert all(Path(path).name=='product-1.png' for path in paths)


def test_product_dedup_reuses_only_same_product(app):
    Client, root=app
    a=Client();a.select('alice')
    for i,color in enumerate(['blue','blue','red']):
        body=new_review(i)
        body['review']['seller_product_uris']=[a.upload(body['id'],color=color)]
        status,result=a.call('/api/review',body)
        assert status==200,result
        assert result['reused_product_images']==(1 if i==1 else 0)
    docs=a.call('/api/reviews')[1]
    assert docs[0]['review']['seller_product_uris']==docs[1]['review']['seller_product_uris']
    assert docs[2]['review']['seller_product_uris']!=docs[0]['review']['seller_product_uris']
    assert len(list((root/'product_img').rglob('*.png')))==2
    other=new_review(3,product_url='https://shopee.vn/product/456/789')
    status,result=a.call('/api/review',other)
    assert status==200 and result['reused_product_images']==0


def test_delete_review_preserves_media_and_excludes_csv_fallback(app):
    from reviewguard.src_data.collection_store import collection_csv,write_atomic
    from openpyxl import load_workbook
    Client,root=app
    a=Client();a.select('alice')
    assert a.call('/api/review',new_review(0))[0]==200
    assert a.call('/api/review',new_review(1))[0]==200
    review=a.call('/api/reviews')[1][0]['review']
    write_atomic(root/'data/raw/self_collected_merged.csv',collection_csv([review]))
    request=dict(id='cus-1-1',version=1,confirmed=True)
    assert a.call('/api/delete-review',dict(request,confirmed=False))[0]==400
    assert a.call('/api/delete-review',dict(request,version=0))[0]==409
    assert a.call('/api/delete-review',request)[0]==200
    assert len(a.call('/api/reviews')[1])==1
    assert a.call('/api/delete-review',request)[0]==410
    assert a.call('/api/review',new_review(0,version=1))[0]==410
    assert a.call('/api/annotate',request)[0]==410
    assert any(row['kind']=='delete_review' for row in a.call('/api/history?id=cus-1-1')[1])
    for uri in review['seller_product_uris']:assert (root/'data/raw'/uri).is_file()
    _,data=a.xlsx()
    book=load_workbook(io.BytesIO(data));values=list(book.active.values);book.close()
    assert len(values)==2 and values[1][0]=='cus-2-1'
    assert a.call('/api/review',new_review(2))[1]['id']=='cus-3-1'
