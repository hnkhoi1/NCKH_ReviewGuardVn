"""Local annotation web app with named annotators and no password login."""
from __future__ import annotations
import os, base64
import argparse, csv, hashlib, hmac, io, json, re, secrets, sqlite3, unicodedata
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
from difflib import SequenceMatcher
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from reviewguard.models.taxonomy import ReviewAnnotation, AdjudicatedLabel
from reviewguard.src_data.schema import RawReviewRecord
from reviewguard.src_data.workbook_headers import HEADER_MAP, OPTIONAL_ANNOTATION_HEADERS
from reviewguard.src_data.collection_store import initialize_catalog, resolve_product, product_fields, merged_export, merged_records, collection_csv, collection_xlsx, write_atomic
from reviewguard.src_data.media_store import initialize_media, product_number, allocate_review, stage_upload, gallery, finalize_media, local_path
CODE_ROOT=Path(__file__).resolve().parents[1]
ROOT=Path(os.getenv('DATA_ROOT',str(CODE_ROOT))).resolve()
from reviewguard.src_data import object_storage
from reviewguard.src_data.postgres import connect_postgres
DB=ROOT/'data/interim/annotation_shared.sqlite3'
LOCAL_CSRF=secrets.token_urlsafe(32)

def annotator_names(c):
    return [r['name'] for r in c.execute('SELECT name FROM annotators ORDER BY rowid')]

def now(): return datetime.now(timezone.utc).isoformat()
@contextmanager
def connect():
    if os.getenv('DATABASE_URL'):
        with connect_postgres() as c:yield c
        return
    c=sqlite3.connect(DB,timeout=15);c.row_factory=sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()

def initialize():
    DB.parent.mkdir(parents=True,exist_ok=True)
    with connect() as c:
        if getattr(c,'postgres',False):c.execute('BEGIN IMMEDIATE')
        c.executescript('''CREATE TABLE IF NOT EXISTS annotators(name TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY,version INTEGER,doc TEXT);
CREATE TABLE IF NOT EXISTS history(seq INTEGER PRIMARY KEY AUTOINCREMENT,at TEXT,actor TEXT,kind TEXT,target TEXT,payload TEXT);
CREATE TABLE IF NOT EXISTS deleted_reviews(id TEXT PRIMARY KEY, actor TEXT NOT NULL, deleted_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,snapshot TEXT,result TEXT);''')
        # Preserve old attribution, without reading passwords or using old sessions.
        if not getattr(c,'postgres',False) and c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone():
            c.execute('INSERT OR IGNORE INTO annotators(name) SELECT name FROM users ORDER BY rowid')
        for row in c.execute('SELECT doc FROM reviews ORDER BY rowid'):
            doc=json.loads(row['doc'])
            for name in [doc['collector'], *doc['annotations']]:
                c.execute('INSERT OR IGNORE INTO annotators VALUES(?)',(name,))
        for name in ['nguoi_1','nguoi_2']:
            if len(annotator_names(c))>=2:break
            c.execute('INSERT OR IGNORE INTO annotators VALUES(?)',(name,))
        initialize_catalog(c)
        initialize_media(c)


def audit(c,user,kind,target,payload):c.execute('INSERT INTO history(at,actor,kind,target,payload) VALUES(?,?,?,?,?)',(now(),user,kind,target,json.dumps(payload,ensure_ascii=False)))
def all_reviews(c):return [dict(json.loads(r['doc']),version=r['version']) for r in c.execute('SELECT * FROM reviews WHERE id NOT IN (SELECT id FROM deleted_reviews) ORDER BY rowid')]
def export_records(c):
    records,previous=merged_records(ROOT/'data/raw/self_collected_merged.csv',all_reviews(c))
    deleted={row['id'] for row in c.execute('SELECT id FROM deleted_reviews')}
    return [record for record in records if record['review_id'] not in deleted],previous

def snapshot(docs):return hashlib.sha256(json.dumps([(d['id'],d['version']) for d in docs]).encode()).hexdigest()
def label(body,user,rid):
    return ReviewAnnotation(annotation_id=rid+':'+user,review_id=rid,annotator_id=user,main_label=body.get('main_label'),sub_labels=body.get('sub_labels',[]),annotator_confidence=body.get('confidence'),notes=body.get('notes')).model_dump(mode='json')
def normalize(text):return ' '.join(unicodedata.normalize('NFC',text).casefold().split())

def analyze(docs,threshold=.85,hours=24):
    if not .5<=threshold<=1 or not 1<=hours<=168:raise ValueError('Ngưỡng 0.5–1; cửa sổ 1–168 giờ.')
    groups=defaultdict(list);result=[];warnings=[]
    for d in docs: groups[(d['review'].get('platform'),d['review'].get('seller_id'),d['review'].get('product_id'))].append(d)
    for scope,items in groups.items():
        if not scope[2]:continue
        if len(items)>300:
            warnings.append(f'{scope}: chỉ so gần giống 300 review đầu/{len(items)}; không dùng kết quả này làm đánh giá toàn tập.')
        selected=items[:300];full_texts=[normalize(d['review']['review_text']) for d in selected];texts=[t[:5000] for t in full_texts]
        edges=[];parent=list(range(len(selected)))
        def find(i):
            while parent[i]!=i:parent[i]=parent[parent[i]];i=parent[i]
            return i
        for i in range(len(selected)):
            for j in range(i):
                a,b=texts[i],texts[j]
                if not a or not b:continue
                exact=full_texts[i]==full_texts[j]
                if not exact and min(len(a),len(b))<20:continue
                if 2*min(len(a),len(b))/(len(a)+len(b))<threshold:continue
                score=1.0 if exact else SequenceMatcher(None,a,b,autojunk=False).ratio()
                if score>=threshold:
                    parent[find(i)]=find(j);edges.append({'a':selected[j]['id'],'b':selected[i]['id'],'similarity':round(score,4),'exact':exact})
        components=defaultdict(list)
        for i in range(len(selected)):components[find(i)].append(selected[i]['id'])
        for ids in components.values():
            if len(ids)>=2:
                result.append({'kind':'similar_text','scope':scope,'members':ids,'evidence':{'pairs':[e for e in edges if e['a'] in ids and e['b'] in ids], 'method':'NFC/casefold/whitespace + SequenceMatcher, text truncated at 5000 characters','threshold':threshold,'warning':'Nhóm nối bằng các cặp giống nhau; không phải mọi cặp trong nhóm đều đạt ngưỡng. Kiểm tra nhập lặp và câu phổ biến.'}})
        timed=[];missing=0
        for d in items:
            value=d['review'].get('posted_at')
            if not value:missing+=1;continue
            dt=datetime.fromisoformat(value.replace('Z','+00:00'))
            if dt.tzinfo is None:missing+=1;continue
            timed.append((dt.timestamp(),d))
        timed.sort(key=lambda x:x[0]);seen=set()
        for i,(start,_) in enumerate(timed):
            window=[d for stamp,d in timed[i:] if stamp-start<=hours*3600]
            if len(window)<3 or len(window)/len(items)<.7:continue
            ids=tuple(sorted(d['id'] for d in window))
            if ids in seen:continue
            seen.add(ids)
            result.append({'kind':'time_concentration','scope':scope,'members':list(ids),'evidence':{'start':timed[i][1]['review']['posted_at'],'hours':hours,'count':len(window),'sample_size':len(items),'share_of_collected_sample':len(window)/len(items),'missing_or_naive_time':missing,'stars':{str(k):sum(d['review'].get('star_rating')==k for d in window) for k in range(1,6)},'warning':'Chỉ là tập trung thời gian trong mẫu đã thu thập; chưa so với tần suất nền, không chứng minh burst/spam trên sàn.'}})
            break
    for i,g in enumerate(result):g['id']=str(i);g['decision']=None
    return {'groups':result,'warnings':warnings,'settings':{'similarity':threshold,'hours':hours,'min_time_reviews':3,'sample_share':.7},'created_at':now()}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,status,data,typ='application/json',download=None):
        content=json.dumps(data,ensure_ascii=False).encode() if typ=='application/json' else data
        self.send_response(status);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(content)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY')
        if download:self.send_header('Content-Disposition',f'attachment; filename="{download}"')
        self.end_headers();self.wfile.write(content)
    def redirect(self, path):
        self.send_response(303)
        self.send_header('Location', path)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', '0')
        self.end_headers()
    def annotator(self,c):
        names=annotator_names(c)
        name=self.headers.get('X-Annotator') or names[0]
        if name not in names:raise ValueError('Người gán nhãn không hợp lệ. Tải lại trang.')
        return {'name':name,'admin':True,'csrf':LOCAL_CSRF}
    def authorized(self):
        if not os.getenv('APP_ACCESS_PASSWORD'):return True
        expected=base64.b64encode((os.getenv('APP_ACCESS_USER','reviewguard')+':'+os.environ['APP_ACCESS_PASSWORD']).encode()).decode()
        if hmac.compare_digest(self.headers.get('Authorization',''),'Basic '+expected):return True
        self.send_response(401)
        self.send_header('WWW-Authenticate','Basic realm="ReviewGuard", charset="UTF-8"')
        self.send_header('Content-Length','0');self.end_headers()
        return False
    def do_GET(self):
        if self.path=='/health':return self.send(200,{'status':'ok'})
        if not self.authorized():return
        try:
            path=urlparse(self.path).path
            with connect() as c:
                if path == '/' or path.lower().endswith('.html'):
                    if path != '/': return self.redirect('/')
                    return self.send(200,(CODE_ROOT/'app/collection/shared.template').read_bytes(),'text/html; charset=utf-8')
                u=self.annotator(c)
                if path=='/api/me':return self.send(200,{'name':u['name'],'admin':bool(u['admin']),'csrf':u['csrf'],'annotators':annotator_names(c)})
                if path=='/api/reviews':return self.send(200,all_reviews(c))
                if path=='/api/products':return self.send(200,[dict(row, product_number=(c.execute('SELECT number FROM media_products WHERE product_id=?',(row['id'],)).fetchone() or [None])[0], seller_product_uris=gallery(c,row['id'])) for row in c.execute('SELECT id,name,source_url,platform,seller_id FROM collection_products ORDER BY rowid DESC')])
                if path=='/api/history':
                    rid=parse_qs(urlparse(self.path).query).get('id',[''])[0]
                    return self.send(200,[dict(r) for r in c.execute('SELECT * FROM history WHERE target=? ORDER BY seq DESC',(rid,))])
                if path=='/api/groups':return self.send(200,[dict(r) for r in c.execute('SELECT * FROM runs ORDER BY rowid DESC LIMIT 10')])
                if path.startswith('/media/'):
                    p=local_path(ROOT,'../../'+path[len('/media/'):])
                    return self.send(200,p.read_bytes(),{'jpg':'image/jpeg','png':'image/png','webp':'image/webp','gif':'image/gif'}[p.suffix[1:]])
            self.send(404,{'error':'Không tìm thấy.'})
        except PermissionError as e:self.send(401,{'error':str(e)})
        except (ValueError,FileNotFoundError) as e:self.send(400,{'error':str(e)})
    def do_POST(self):
        if not self.authorized():return
        created=[]
        consumed=[]
        reused=[]
        saved=False
        try:
            origin=self.headers.get('Origin')
            if origin and origin!=os.getenv('APP_BASE_URL','http://'+self.headers.get('Host','')).rstrip('/'):raise PermissionError('Origin không hợp lệ.')
            length=int(self.headers.get('Content-Length',0))
            if not 0<length<=21*1024*1024:raise ValueError('Yêu cầu quá lớn/rỗng.')
            raw=self.rfile.read(length);path=urlparse(self.path).path
            b={} if path=='/api/image' else json.loads(raw)
            with connect() as c:
                c.execute('BEGIN IMMEDIATE')
                u=self.annotator(c);name=u['name']
                if not hmac.compare_digest(self.headers.get('X-CSRF-Token',''),u['csrf']):raise PermissionError('Phiên không hợp lệ. Tải lại trang.')
                if path=='/api/image':
                    query=parse_qs(urlparse(self.path).query)
                    role=query.get('role',[''])[0]
                    uri=stage_upload(c,ROOT,name,query.get('draft',[''])[0],role,raw)
                    created.append(local_path(ROOT,uri))
                    audit(c,name,'image_upload',uri,{'role':role})
                    for path in created:object_storage.persist(ROOT,path)
                    c.commit();saved=True
                    return self.send(200,{'path':uri})
                if path=='/api/delete-review':
                    row=c.execute('SELECT * FROM reviews WHERE id=?',(b.get('id'),)).fetchone()
                    if not row:raise ValueError('Review không tồn tại.')
                    if c.execute('SELECT 1 FROM deleted_reviews WHERE id=?',(b['id'],)).fetchone():
                        return self.send(410,{'error':'Review đã được xóa.'})
                    if b.get('version')!=row['version']:
                        return self.send(409,{'error':'Review đã thay đổi. Tải lại trước khi xóa.'})
                    if b.get('confirmed') is not True:raise ValueError('Cần xác nhận xóa review.')
                    c.execute('INSERT INTO deleted_reviews VALUES(?,?,?)',(b['id'],name,now()))
                    audit(c,name,'delete_review',b['id'],{'state':json.loads(row['doc']),'version':row['version']})
                    c.commit();return self.send(200,{})
                if path=='/api/review':
                    rid=b.get('id') or 'draft-'+secrets.token_hex(12);draft=rid
                    mapped=c.execute('SELECT review_id FROM media_drafts WHERE draft=?',(draft,)).fetchone()
                    if mapped:rid=mapped['review_id']
                    if c.execute('SELECT 1 FROM deleted_reviews WHERE id=?',(rid,)).fetchone():return self.send(410,{'error':'Review đã được xóa.'})
                    old=c.execute('SELECT * FROM reviews WHERE id=?',(rid,)).fetchone()
                    d=json.loads(old['doc']) if old else {'id':rid,'collector':name,'annotations':{},'final':None,'created_at':now()}
                    if old and b.get('version')!=old['version']:return self.send(409,{'error':'Dữ liệu đã đổi. Tải lại trước khi sửa.'})
                    if old and d['collector']!=name:raise PermissionError('Chỉ người thu thập sửa dữ liệu nguồn; dùng chức năng đối chiếu để gán nhãn.')
                    if d['final']:raise ValueError('Đã chốt. Cần mở lại trước khi sửa.')
                    incoming=dict(b['review'])
                    if old:
                        # Editing text/labels must never silently reassign a product.
                        incoming.update({key:d['review'].get(key) for key in ['product_id','seller_id','product_name','source_url','platform']})
                    else:
                        product=resolve_product(c,existing_id=b.get('existing_product_id'),source_url=b.get('product_url',''),name=b.get('product_name',''))
                        incoming.update(product_fields(product))
                    if old:
                        rn=c.execute('SELECT number FROM media_reviews WHERE review_id=?',(rid,)).fetchone()['number']
                        pn=product_number(c,incoming['product_id'])
                    else:
                        rid,rn,pn=allocate_review(c,draft,incoming['product_id'])
                        d['id']=rid
                    # Validate label before creating permanent media files.
                    label(b,name,rid)
                    finalize_media(c,ROOT,name,draft,rid,rn,pn,incoming,d.get('review',{}),created,consumed,reused)
                    review=RawReviewRecord.model_validate(dict(incoming,review_id=rid,source='self_collected',source_dataset='ReviewGuard shared'))
                    if not review.review_text.strip() or not review.product_id:raise ValueError('Cần nội dung và sản phẩm.')
                    if 'notes' not in b:b['notes']=d['annotations'].get(name,{}).get('label',{}).get('notes')
                    if old and d['review']!=review.model_dump(mode='json'):d['annotations']={}
                    d['review']=review.model_dump(mode='json');d['annotations'][name]={'label':label(b,name,rid),'verified':b.get('verified') is True,'at':now()}
                    version=old['version']+1 if old else 1
                    c.execute('INSERT OR REPLACE INTO reviews VALUES(?,?,?)',(rid,version,json.dumps(d,ensure_ascii=False)))
                    audit(c,name,'collect_or_edit',rid,dict(d,version=version))
                    for path in created:object_storage.persist(ROOT,path)
                    if reused:audit(c,name,'product_images_reused',rid,{'images':reused})
                    c.commit();saved=True
                    return self.send(200,{'id':rid,'reused_product_images':len(reused)})
                if path in ['/api/annotate','/api/finalize','/api/reopen']:
                    if c.execute('SELECT 1 FROM deleted_reviews WHERE id=?',(b.get('id'),)).fetchone():return self.send(410,{'error':'Review đã được xóa.'})
                    row=c.execute('SELECT * FROM reviews WHERE id=?',(b.get('id'),)).fetchone()
                    if not row:raise ValueError('Review không tồn tại.')
                    if b.get('version')!=row['version']:return self.send(409,{'error':'Phiên bản đã đổi. Tải lại dữ liệu.'})
                    d=json.loads(row['doc'])
                    if 'notes' not in b:b['notes']=d['annotations'].get(name,{}).get('label',{}).get('notes')
                    if path=='/api/reopen':
                        if not u['admin']:raise PermissionError('Cần quyền phân xử.')
                        d['final']=None
                    else:
                        if d['final']:raise ValueError('Review đã chốt; mở lại trước khi sửa.')
                        annotation=label(b,name,d['id'])
                        if path=='/api/finalize':
                            if not u['admin'] or name==d['collector']:raise PermissionError('Người thu thập không được tự chốt review của mình.')
                            if b.get('verified') is not True:raise ValueError('Phải xác nhận đã đối chiếu nguồn.')
                            decision=AdjudicatedLabel(review_id=d['id'],main_label=b['main_label'],sub_labels=b.get('sub_labels',[]),adjudicator_id=name,notes=b['notes'])
                            d['final']={'label':decision.model_dump(mode='json'),'at':now()}
                        if path!='/api/finalize' or name not in d['annotations']:
                            d['annotations'][name]={'label':annotation,'verified':b.get('verified') is True,'at':now()}
                    version=row['version']+1;c.execute('UPDATE reviews SET version=?,doc=? WHERE id=?',(version,json.dumps(d,ensure_ascii=False),d['id']));audit(c,name,path[5:],d['id'],{'state':d,'reason':b.get('notes'),'version':version});c.commit();return self.send(200,{})
                if path=='/api/analyze':
                    docs=all_reviews(c);result=analyze(docs,float(b.get('threshold',.85)),float(b.get('hours',24)));rid=secrets.token_hex(12)
                    c.execute('INSERT INTO runs VALUES(?,?,?)',(rid,snapshot(docs),json.dumps(result,ensure_ascii=False)));audit(c,name,'group_analysis',rid,result);c.commit();return self.send(200,{'id':rid,'result':result})
                if path=='/api/group-decision':
                    if not u['admin']:raise PermissionError('Cần quyền quản trị viên.')
                    run=c.execute('SELECT * FROM runs WHERE id=?',(b.get('run_id'),)).fetchone()
                    if not run or run['snapshot']!=snapshot(all_reviews(c)):return self.send(409,{'error':'Dữ liệu đã thay đổi. Chạy rà soát nhóm lại.'})
                    if b.get('status') not in ['suspected','dismissed','uncertain']:raise ValueError('Chọn quyết định nhóm.')
                    result=json.loads(run['result']);g=next(g for g in result['groups'] if g['id']==b.get('group_id'))
                    if g.get('decision')!=b.get('previous_decision'):return self.send(409,{'error':'Quyết định nhóm đã đổi. Tải lại.'})
                    g['decision']={'status':b['status'],'notes':b.get('notes',(g.get('decision') or {}).get('notes')),'actor':name,'at':now()};c.execute('UPDATE runs SET result=? WHERE id=?',(json.dumps(result,ensure_ascii=False),b['run_id']));audit(c,name,'group_decision',b['run_id'],g);c.commit();return self.send(200,{})
                if path=='/api/export-xlsx':
                    records,_=export_records(c)
                    content=collection_xlsx(records)
                    audit(c,name,'export_xlsx','self_collected_dataset.xlsx',{'rows':len(records)})
                    c.commit()
                    return self.send(200,content,'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',download='self_collected_dataset.xlsx')
                if path=='/api/export':
                    p=ROOT/'data/raw/self_collected_merged.csv'
                    records,previous=export_records(c)
                    content=collection_csv(records)
                    # Retain the prior snapshot in the authenticated audit log.
                    audit(c,name,'export_snapshot',p.name,{'previous_rows':previous})
                    write_atomic(p,content)
                    c.commit();return self.send(200,{'path':p.relative_to(ROOT).as_posix(),'csv':content})
                self.send(404,{'error':'Không tìm thấy.'})
        except PermissionError as e:self.send(403,{'error':str(e)})
        except (ValueError,KeyError,TypeError,StopIteration) as e:self.send(400,{'error':str(e)})
        except Exception as exc:
            reference = secrets.token_hex(4)
            details = getattr(exc, 'response', {})
            code = details.get('Error', {}).get('Code') if isinstance(details, dict) else None
            code = str(code or getattr(exc, 'sqlstate', None) or type(exc).__name__)
            code = re.sub(r'[^a-zA-Z0-9_-]', '', code)[:64]
            endpoint = urlparse(self.path).path
            print(f"Request failed ref={reference} endpoint={endpoint} code={code}", flush=True)
            message = {
                'AccessDenied': 'Kho ảnh từ chối truy cập. Kiểm tra quyền ghi của tài khoản lưu trữ.',
                'NoSuchBucket': 'Không tìm thấy bucket ảnh. Kiểm tra STORAGE_BUCKET.',
                'InvalidAccessKeyId': 'Kho ảnh từ chối access key. Kiểm tra cấu hình lưu trữ.',
                'SignatureDoesNotMatch': 'Chữ ký truy cập kho ảnh không hợp lệ. Kiểm tra thông tin kết nối lưu trữ.',
            }.get(code, 'Máy chủ chưa xử lý được yêu cầu.')
            self.send(500, {'error': f'{message} Mã tra cứu: {reference}.'})
        finally:
            if saved:
                for path in consumed:
                    try:object_storage.remove(ROOT,path)
                    except OSError:pass  # A locked staging file may be cleaned later.
            if not saved:
                for path in created:
                    object_storage.remove(ROOT,path)

def main():
    global DB
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host',default='0.0.0.0' if os.getenv('PORT') else '127.0.0.1')
    parser.add_argument('--port',type=int,default=int(os.getenv('PORT','8765')))
    parser.add_argument('--db',type=Path,default=DB)
    args=parser.parse_args()
    if args.host not in {'127.0.0.1','localhost'}:
        if not all(os.getenv(k) for k in ['APP_ACCESS_PASSWORD','APP_BASE_URL','DATABASE_URL','STORAGE_BUCKET','STORAGE_ENDPOINT_URL','STORAGE_ACCESS_KEY_ID','STORAGE_SECRET_ACCESS_KEY']):
            parser.error('Cloud cần Neon, Object Storage, APP_BASE_URL và APP_ACCESS_PASSWORD.')
    DB=args.db
    initialize()
    print(f'Open http://{args.host}:{args.port} (shared database: {DB})',flush=True)
    ThreadingHTTPServer((args.host,args.port),Handler).serve_forever()
if __name__=='__main__':
    try:main()
    except ValueError as exc:raise SystemExit(str(exc))
    except (KeyboardInterrupt,EOFError):raise SystemExit('Đã dừng.')
