"""Local annotation web app; opens directly, with optional --require-login."""
from __future__ import annotations
import argparse, csv, getpass, hashlib, hmac, io, json, re, secrets, sqlite3, sys, time, unicodedata
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
from difflib import SequenceMatcher
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from reviewguard.models.taxonomy import ReviewAnnotation, AdjudicatedLabel
from reviewguard.src_data.schema import RawReviewRecord
from reviewguard.src_data.workbook_headers import HEADER_MAP, OPTIONAL_ANNOTATION_HEADERS
from reviewguard.src_data.collection_store import initialize_catalog, resolve_product, product_fields, merged_export, merged_records, collection_xlsx, write_atomic
ROOT=Path(__file__).resolve().parents[1]
DB=ROOT/'data/interim/annotation_shared.sqlite3'
REQUIRE_LOGIN=False
LOCAL_CSRF=secrets.token_urlsafe(32)

def annotator_names(c):
    names=[r['name'] for r in c.execute('SELECT name FROM users ORDER BY rowid')]
    if not names:
        for row in c.execute('SELECT doc FROM reviews ORDER BY rowid'):
            doc=json.loads(row['doc'])
            for name in [doc['collector'], *doc['annotations']]:
                if name not in names:names.append(name)
    for name in ['nguoi_1','nguoi_2']:
        if len(names)>=2:break
        if name not in names:names.append(name)
    return names

def now(): return datetime.now(timezone.utc).isoformat()
@contextmanager
def connect():
    c=sqlite3.connect(DB,timeout=15);c.row_factory=sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()

def initialize():
    DB.parent.mkdir(parents=True,exist_ok=True)
    with connect() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY,salt TEXT,hash TEXT,admin INTEGER);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,name TEXT,csrf TEXT,expires REAL);
CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY,version INTEGER,doc TEXT);
CREATE TABLE IF NOT EXISTS history(seq INTEGER PRIMARY KEY AUTOINCREMENT,at TEXT,actor TEXT,kind TEXT,target TEXT,payload TEXT);
CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,snapshot TEXT,result TEXT);
CREATE TABLE IF NOT EXISTS attempts(ip TEXT PRIMARY KEY,count INTEGER,until REAL);''')
        initialize_catalog(c)

def password_hash(password,salt):return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600000).hex()


def validate_credentials(name, password):
    if not re.fullmatch(r'[A-Za-z0-9_-]{2,40}', name):
        raise ValueError('Tên tài khoản cần 2–40 chữ Latin, số, dấu _ hoặc -.')
    if len(password) < 12:
        raise ValueError('Mật khẩu cần ít nhất 12 ký tự.')


def create_accounts(accounts):
    if len(accounts) != 2 or len({name for name, _ in accounts}) != 2:
        raise ValueError('Cần hai tài khoản có tên khác nhau.')
    for name, password in accounts:
        validate_credentials(name, password)
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT count(*) FROM users').fetchone()[0]:
            raise ValueError('Đã có tài khoản. Dùng --reset-password TEN_TAI_KHOAN --password-window để đặt lại mật khẩu; không xóa database.')
        for name, password in accounts:
            salt = secrets.token_hex(16)
            c.execute('INSERT INTO users VALUES(?,?,?,1)', (name, salt, password_hash(password, salt)))


def reset_password(name, password):
    validate_credentials(name, password)
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT 1 FROM users WHERE name=?', (name,)).fetchone():
            raise ValueError('Tài khoản không tồn tại. Kiểm tra tên tài khoản và --db.')
        salt = secrets.token_hex(16)
        c.execute('UPDATE users SET salt=?,hash=? WHERE name=?', (salt, password_hash(password, salt), name))
        c.execute('DELETE FROM sessions WHERE name=?', (name,))
        audit(c, 'local_operator', 'password_reset', name, {'sessions_revoked': True})


def read_password(prompt):
    """Mask Windows console input; never fall back to echoed input in a pipe."""
    if not sys.stdin.isatty():
        raise ValueError('Terminal không hỗ trợ nhập mật khẩu. Dùng --setup-window hoặc --reset-password TEN --password-window.')
    if sys.platform != 'win32':
        return getpass.getpass(prompt)
    import msvcrt
    print(prompt, end='', flush=True)
    chars = []
    while True:
        char = msvcrt.getwch()
        if char == '\x03':
            print(); raise KeyboardInterrupt
        if char in ('\r', '\n'):
            print(); return ''.join(chars)
        if char in ('\x00', '\xe0'):
            msvcrt.getwch(); continue
        if char == '\b':
            if chars:
                chars.pop(); print('\b \b', end='', flush=True)
        elif char.isprintable():
            chars.append(char); print('*', end='', flush=True)


def prompt_password():
    while True:
        password = read_password('Mật khẩu mới (ít nhất 12 ký tự): ')
        repeated = read_password('Nhập lại mật khẩu: ')
        if len(password) >= 12 and password == repeated:
            return password
        print('Mật khẩu quá ngắn hoặc hai lần nhập khác nhau. Vui lòng nhập lại.')


def account_window(reset_name=None):
    """Local, explicit account setup window; no web registration endpoint."""
    import tkinter as tk
    from tkinter import ttk, messagebox
    window = tk.Tk()
    window.title('ReviewGuard VN · ' + ('Đặt lại mật khẩu' if reset_name else 'Tạo hai tài khoản'))
    window.resizable(False, False)
    frame = ttk.Frame(window, padding=24); frame.pack(fill='both', expand=True)
    ttk.Label(frame, text='Mật khẩu từ 12 ký tự. Thông tin được lưu trên máy này.').grid(row=0, column=0, columnspan=2, pady=8)
    entries = []
    for index in range(1 if reset_name else 2):
        row = 1 + index * 4
        fields = []
        for offset, title in enumerate(['Tên tài khoản', 'Mật khẩu mới', 'Nhập lại mật khẩu']):
            ttk.Label(frame, text=f'{index+1}. {title}').grid(row=row+offset, column=0, sticky='w', pady=5)
            field = ttk.Entry(frame, width=34, show='*' if offset else '')
            field.grid(row=row+offset, column=1, pady=5)
            fields.append(field)
        if reset_name:
            fields[0].insert(0, reset_name); fields[0].configure(state='readonly')
        entries.append(fields)
    visible = tk.BooleanVar(value=False)
    def toggle():
        for fields in entries:
            for field in fields[1:]: field.configure(show='' if visible.get() else '*')
    ttk.Checkbutton(frame, text='Hiện mật khẩu', variable=visible, command=toggle).grid(row=10, column=0, columnspan=2, sticky='w')
    completed = False
    def submit():
        nonlocal completed
        try:
            accounts = []
            for name, password, confirmation in entries:
                if password.get() != confirmation.get():
                    raise ValueError('Hai lần nhập mật khẩu chưa giống nhau.')
                accounts.append((name.get().strip(), password.get()))
            if reset_name: reset_password(*accounts[0])
            else: create_accounts(accounts)
        except ValueError as exc:
            messagebox.showerror('Chưa lưu được', str(exc), parent=window); return
        completed = True
        messagebox.showinfo('Đã lưu', 'Đã lưu tài khoản/mật khẩu. Có thể đóng cửa sổ và khởi động server.', parent=window)
        window.destroy()
    ttk.Button(frame, text='Lưu mật khẩu' if reset_name else 'Tạo hai tài khoản', command=submit).grid(row=11, column=0, columnspan=2, pady=16)
    entries[0][1 if reset_name else 0].focus_set()
    window.mainloop()
    return completed


class AuthenticationRequired(PermissionError):
    pass
def audit(c,user,kind,target,payload):c.execute('INSERT INTO history(at,actor,kind,target,payload) VALUES(?,?,?,?,?)',(now(),user,kind,target,json.dumps(payload,ensure_ascii=False)))
def all_reviews(c):return [dict(json.loads(r['doc']),version=r['version']) for r in c.execute('SELECT * FROM reviews ORDER BY rowid')]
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
    def send(self,status,data,typ='application/json',cookie=None,download=None):
        content=json.dumps(data,ensure_ascii=False).encode() if typ=='application/json' else data
        self.send_response(status);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(content)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY')
        if cookie:self.send_header('Set-Cookie',cookie)
        if download:self.send_header('Content-Disposition',f'attachment; filename="{download}"')
        self.end_headers();self.wfile.write(content)
    def redirect(self, path):
        self.send_response(303)
        self.send_header('Location', path)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', '0')
        self.end_headers()
    def session(self,c):
        if not REQUIRE_LOGIN:
            names=annotator_names(c)
            name=self.headers.get('X-Annotator') or names[0]
            if name not in names:raise ValueError('Người gán nhãn không hợp lệ. Tải lại trang.')
            return {'name':name,'admin':True,'csrf':LOCAL_CSRF,'token':''}
        jar=SimpleCookie();jar.load(self.headers.get('Cookie',''));token=jar.get('session');token=token.value if token else ''
        r=c.execute('SELECT s.*,u.admin FROM sessions s JOIN users u ON s.name=u.name WHERE token=? AND expires>?',(hashlib.sha256(token.encode()).hexdigest(),time.time())).fetchone()
        if not r:raise AuthenticationRequired('Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.')
        return r
    def do_GET(self):
        try:
            path=urlparse(self.path).path
            with connect() as c:
                if path == '/login':
                    try:
                        self.session(c)
                    except AuthenticationRequired:
                        return self.send(200,(ROOT/'app/collection/login.template').read_bytes(),'text/html; charset=utf-8')
                    return self.redirect('/')
                if path == '/' or path.lower().endswith('.html'):
                    try:
                        self.session(c)
                    except AuthenticationRequired:
                        return self.redirect('/login')
                    if path != '/': return self.redirect('/')
                    return self.send(200,(ROOT/'app/collection/shared.template').read_bytes(),'text/html; charset=utf-8')
                u=self.session(c)
                if path=='/api/me':return self.send(200,{'name':u['name'],'admin':bool(u['admin']),'csrf':u['csrf'],'login_required':REQUIRE_LOGIN,'annotators':annotator_names(c) if not REQUIRE_LOGIN else [u['name']]})
                if path=='/api/reviews':return self.send(200,all_reviews(c))
                if path=='/api/products':return self.send(200,[dict(row) for row in c.execute('SELECT id,name,source_url,platform,seller_id FROM collection_products ORDER BY rowid DESC')])
                if path=='/api/history':
                    rid=parse_qs(urlparse(self.path).query).get('id',[''])[0]
                    return self.send(200,[dict(r) for r in c.execute('SELECT * FROM history WHERE target=? ORDER BY seq DESC',(rid,))])
                if path=='/api/groups':return self.send(200,[dict(r) for r in c.execute('SELECT * FROM runs ORDER BY rowid DESC LIMIT 10')])
                if path.startswith('/media/'):
                    parts=path.split('/')
                    if len(parts)!=4 or parts[2] not in ['customer_img','product_img'] or not re.fullmatch(r'[a-f0-9]+\.(jpg|png|webp|gif)',parts[3]):raise ValueError('Ảnh không hợp lệ.')
                    p=ROOT/parts[2]/parts[3]
                    return self.send(200,p.read_bytes(),{'jpg':'image/jpeg','png':'image/png','webp':'image/webp','gif':'image/gif'}[p.suffix[1:]])
            self.send(404,{'error':'Không tìm thấy.'})
        except PermissionError as e:self.send(401,{'error':str(e)})
        except (ValueError,FileNotFoundError) as e:self.send(400,{'error':str(e)})
    def do_POST(self):
        try:
            origin=self.headers.get('Origin')
            if origin and origin!='http://'+self.headers.get('Host',''):raise PermissionError('Origin không hợp lệ.')
            length=int(self.headers.get('Content-Length',0))
            if not 0<length<=21*1024*1024:raise ValueError('Yêu cầu quá lớn/rỗng.')
            raw=self.rfile.read(length);path=urlparse(self.path).path
            b={} if path=='/api/image' else json.loads(raw)
            with connect() as c:
                c.execute('BEGIN IMMEDIATE')
                if path=='/api/login':
                    ip=self.client_address[0];attempt=c.execute('SELECT * FROM attempts WHERE ip=?',(ip,)).fetchone()
                    if attempt and attempt['count']>=10 and attempt['until']>time.time():return self.send(429,{'error':'Thử lại sau 5 phút.'})
                    u=c.execute('SELECT * FROM users WHERE name=?',(b.get('name'),)).fetchone()
                    if not u or not hmac.compare_digest(password_hash(b.get('password',''),u['salt']),u['hash']):
                        count=attempt['count']+1 if attempt and attempt['until']>time.time() else 1
                        c.execute('INSERT OR REPLACE INTO attempts VALUES(?,?,?)',(ip,count,time.time()+300));c.commit();return self.send(401,{'error':'Sai tài khoản hoặc mật khẩu.'})
                    c.execute('DELETE FROM attempts WHERE ip=?',(ip,));token=secrets.token_urlsafe(32);csrf=secrets.token_urlsafe(24)
                    c.execute('INSERT INTO sessions VALUES(?,?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),u['name'],csrf,time.time()+8*3600));c.commit()
                    return self.send(200,{'name':u['name'],'admin':bool(u['admin']),'csrf':csrf},cookie=f'session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800')
                u=self.session(c);name=u['name']
                if not hmac.compare_digest(self.headers.get('X-CSRF-Token',''),u['csrf']):raise PermissionError('Phiên không hợp lệ. Tải lại trang.')
                if path=='/api/logout':
                    c.execute('DELETE FROM sessions WHERE token=?',(u['token'],));c.commit();return self.send(200,{},cookie='session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0')
                if path=='/api/image':
                    from PIL import Image
                    im=Image.open(io.BytesIO(raw));im.verify();ext={'JPEG':'jpg','PNG':'png','WEBP':'webp','GIF':'gif'}.get(im.format)
                    role=parse_qs(urlparse(self.path).query).get('role',[''])[0]
                    if role not in ['review','product'] or not ext:raise ValueError('Ảnh/loại ảnh không hợp lệ.')
                    folder='customer_img' if role=='review' else 'product_img';filename=secrets.token_hex(16)+'.'+ext
                    (ROOT/folder).mkdir(exist_ok=True);(ROOT/folder/filename).write_bytes(raw)
                    audit(c,name,'image_upload',filename,{'folder':folder});c.commit();return self.send(200,{'path':'../../'+folder+'/'+filename})
                if path=='/api/review':
                    rid=b.get('id') or 'rv-'+secrets.token_hex(12);old=c.execute('SELECT * FROM reviews WHERE id=?',(rid,)).fetchone()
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
                    review=RawReviewRecord.model_validate(dict(incoming,review_id=rid,source='self_collected',source_dataset='ReviewGuard shared'))
                    if not review.review_text.strip() or not review.product_id:raise ValueError('Cần nội dung và sản phẩm.')
                    if 'notes' not in b:b['notes']=d['annotations'].get(name,{}).get('label',{}).get('notes')
                    if old and d['review']!=review.model_dump(mode='json'):d['annotations']={}
                    d['review']=review.model_dump(mode='json');d['annotations'][name]={'label':label(b,name,rid),'verified':b.get('verified') is True,'at':now()}
                    version=old['version']+1 if old else 1
                    c.execute('INSERT OR REPLACE INTO reviews VALUES(?,?,?)',(rid,version,json.dumps(d,ensure_ascii=False)));audit(c,name,'collect_or_edit',rid,dict(d,version=version));c.commit();return self.send(200,{'id':rid})
                if path in ['/api/annotate','/api/finalize','/api/reopen']:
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
                    records,_=merged_records(ROOT/'data/raw/self_collected_merged.csv',all_reviews(c))
                    content=collection_xlsx(records)
                    audit(c,name,'export_xlsx','self_collected_dataset.xlsx',{'rows':len(records)})
                    c.commit()
                    return self.send(200,content,'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',download='self_collected_dataset.xlsx')
                if path=='/api/export':
                    p=ROOT/'data/raw/self_collected_merged.csv'
                    content,previous=merged_export(p,all_reviews(c))
                    # Retain the prior snapshot in the authenticated audit log.
                    audit(c,name,'export_snapshot',p.name,{'previous_rows':previous})
                    write_atomic(p,content)
                    c.commit();return self.send(200,{'path':p.relative_to(ROOT).as_posix(),'csv':content})
                self.send(404,{'error':'Không tìm thấy.'})
        except AuthenticationRequired as e:self.send(401,{'error':str(e)})
        except PermissionError as e:self.send(403,{'error':str(e)})
        except (ValueError,KeyError,TypeError,StopIteration) as e:self.send(400,{'error':str(e)})
        except Exception:self.send(500,{'error':'Lỗi xử lý máy chủ. Kiểm tra dữ liệu và thử lại.'})

def main():
    global DB, REQUIRE_LOGIN
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-login',action='store_true',help='Enable the optional legacy password login.')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--setup',action='store_true',help='Create two accounts in the terminal (masked input).')
    mode.add_argument('--setup-window',action='store_true',help='Create two accounts using a local password window.')
    mode.add_argument('--reset-password',metavar='USERNAME',help='Reset a local account without deleting reviews.')
    parser.add_argument('--password-window',action='store_true',help='Use a local window with --reset-password.')
    parser.add_argument('--host',default='127.0.0.1');parser.add_argument('--port',type=int,default=8765);parser.add_argument('--db',type=Path,default=DB)
    args=parser.parse_args()
    if args.password_window and not args.reset_password:parser.error('--password-window requires --reset-password USERNAME')
    REQUIRE_LOGIN=args.require_login
    if not REQUIRE_LOGIN and args.host not in {'127.0.0.1','localhost','::1'}:parser.error('Chế độ không đăng nhập chỉ chạy trên localhost. Dùng --require-login nếu mở qua mạng.')
    DB=args.db;initialize()
    if args.setup or args.setup_window:
        with connect() as c:
            if c.execute('SELECT count(*) FROM users').fetchone()[0]:raise SystemExit('Đã có tài khoản. Dùng --reset-password TEN --password-window; không xóa database.')
        if args.setup_window:
            if not account_window():print('Đã hủy, không tạo tài khoản.');return
        else:
            accounts=[]
            for i in range(2):
                while True:
                    name=input(f'Tên người gán nhãn {i+1}: ').strip()
                    if re.fullmatch(r'[A-Za-z0-9_-]{2,40}',name) and name not in [n for n,_ in accounts]:break
                    print('Tên phải khác nhau, gồm 2–40 chữ Latin, số, _ hoặc -.')
                accounts.append((name,prompt_password()))
            create_accounts(accounts)
        print('Đã tạo hai tài khoản. Chạy lại lệnh không kèm --setup/--setup-window.');return
    if args.reset_password:
        if args.password_window:
            if not account_window(args.reset_password):print('Đã hủy, mật khẩu không thay đổi.');return
        else:reset_password(args.reset_password,prompt_password())
        print('Đã đặt lại mật khẩu và thu hồi phiên đăng nhập cũ. Review được giữ nguyên.');return
    with connect() as c:
        if REQUIRE_LOGIN and c.execute('SELECT count(*) FROM users').fetchone()[0]!=2:raise SystemExit('Chưa có đủ hai tài khoản. Chạy --setup-window để tạo tài khoản.')
    print(f'Open http://{args.host}:{args.port} (shared database: {DB})',flush=True)
    ThreadingHTTPServer((args.host,args.port),Handler).serve_forever()
if __name__=='__main__':
    try:main()
    except ValueError as exc:raise SystemExit(str(exc))
    except (KeyboardInterrupt,EOFError):raise SystemExit('Đã dừng. Nếu không nhập được mật khẩu trong terminal, dùng --setup-window.')
