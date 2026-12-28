"""Transactional media numbering; final filenames never count uploaded photos."""
import io
import json
import re
import secrets
from pathlib import Path

from PIL import Image
from reviewguard.image_compare import compare_images
from .image_dedup import find_duplicate
from . import object_storage


def initialize_media(c):
    c.executescript('''
    CREATE TABLE IF NOT EXISTS media_products(number INTEGER PRIMARY KEY AUTOINCREMENT, product_id TEXT UNIQUE NOT NULL);
    CREATE TABLE IF NOT EXISTS media_reviews(number INTEGER PRIMARY KEY AUTOINCREMENT, review_id TEXT UNIQUE NOT NULL);
    CREATE TABLE IF NOT EXISTS media_uploads(path TEXT PRIMARY KEY, actor TEXT NOT NULL, draft TEXT NOT NULL, role TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS media_drafts(draft TEXT PRIMARY KEY, review_id TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS product_images(product_id TEXT NOT NULL, path TEXT NOT NULL, PRIMARY KEY(product_id,path));
    ''')
    for row in c.execute('SELECT doc FROM reviews ORDER BY rowid').fetchall():
        d = json.loads(row['doc'])
        pid = d['review'].get('product_id')
        if pid:
            product_number(c, pid)
            if not c.execute('SELECT 1 FROM media_reviews WHERE review_id=?', (d['id'],)).fetchone():
                c.execute('INSERT INTO media_reviews(review_id) VALUES(?)', (d['id'],))
            for uri in d['review'].get('seller_product_uris', []):
                c.execute('INSERT OR IGNORE INTO product_images VALUES(?,?)', (pid, uri))


def product_number(c, pid):
    row = c.execute('SELECT number FROM media_products WHERE product_id=?', (pid,)).fetchone()
    if row:
        return row['number']
    return c.execute('INSERT INTO media_products(product_id) VALUES(?)', (pid,)).lastrowid


def allocate_review(c, draft, pid):
    pn = product_number(c, pid)
    rn = c.execute('INSERT INTO media_reviews(review_id) VALUES(?)', ('pending:' + secrets.token_hex(16),)).lastrowid
    rid = f'cus-{rn}-{pn}'
    c.execute('UPDATE media_reviews SET review_id=? WHERE number=?', (rid, rn))
    c.execute('INSERT INTO media_drafts VALUES(?,?)', (draft, rid))
    return rid, rn, pn


def local_path(root, uri, *, fetch=True):
    # Only image storage paths may be read. Never follow arbitrary file paths/URLs.
    value = str(uri).replace('\\', '/')
    if not value.startswith('../../'):
        raise ValueError('Đường dẫn ảnh không hợp lệ.')
    relative = value[6:]
    if not re.fullmatch(r'(?:cus_img|customer_img|product_img|data/interim/image_uploads)/[A-Za-z0-9_./-]+\.(?:jpg|png|webp|gif)', relative):
        raise ValueError('Đường dẫn ảnh không hợp lệ.')
    base = Path(root).resolve()
    path = (base / relative).resolve()
    allowed = [base / f for f in ('cus_img', 'customer_img', 'product_img', 'data/interim/image_uploads')]
    if not path.is_relative_to(base) or not any(path.is_relative_to(folder.resolve()) for folder in allowed) or '..' in Path(relative).parts:
        raise ValueError('Đường dẫn ảnh vượt thư mục lưu trữ.')
    if fetch:
        object_storage.ensure_local(root, path)
    return path


def validate_image(path):
    try:
        with Image.open(path) as im:
            im.verify()
    except (OSError, ValueError) as exc:
        raise ValueError('Không đọc được ảnh đã chọn; hãy tải lại ảnh.') from exc


def stage_upload(c, root, actor, draft, role, raw):
    if role not in ('review', 'product') or not draft or len(draft) > 200:
        raise ValueError('Ảnh phải gắn với một bản nháp review hợp lệ.')
    try:
        with Image.open(io.BytesIO(raw)) as im:
            ext = {'JPEG': 'jpg', 'PNG': 'png', 'WEBP': 'webp', 'GIF': 'gif'}.get(im.format)
            im.verify()
    except (OSError, ValueError) as exc:
        raise ValueError('File không phải ảnh hợp lệ.') from exc
    if not ext:
        raise ValueError('Định dạng ảnh chưa hỗ trợ.')
    uri = '../../data/interim/image_uploads/' + secrets.token_hex(16) + '.' + ext
    path = local_path(root, uri, fetch=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as handle:
        handle.write(raw)
    c.execute('INSERT INTO media_uploads VALUES(?,?,?,?)', (uri, actor, draft, role))
    return uri


def gallery(c, pid):
    return [r['path'] for r in c.execute('SELECT path FROM product_images WHERE product_id=? ORDER BY rowid', (pid,))]


def finalize_media(c, root, actor, draft, rid, rn, pn, incoming, previous, created, consumed, reused):
    """Caller holds BEGIN IMMEDIATE and removes created files if transaction fails."""
    pid = incoming['product_id']
    for role, key in [('product', 'seller_product_uris'), ('review', 'review_image_uris')]:
        permitted = set(previous.get(key, []))
        if role == 'product':
            permitted.update(gallery(c, pid))
        supplied = incoming.get(key, [])
        if role == 'product' and not supplied:
            supplied = gallery(c, pid)
        final = []
        for uri in dict.fromkeys(supplied):
            source = local_path(root, uri)
            validate_image(source)
            if uri in permitted:
                final.append(uri)
                continue
            upload = c.execute('SELECT * FROM media_uploads WHERE path=? AND actor=? AND draft=? AND role=?',
                               (uri, actor, draft, role)).fetchone()
            if not upload:
                raise ValueError('Ảnh không thuộc review/sản phẩm đang lưu. Hãy chọn lại ảnh.')
            if role == 'product':
                candidates = []
                for existing in gallery(c, pid):
                    try:
                        candidates.append((existing, local_path(root, existing)))
                    except ValueError:
                        continue
                duplicate = find_duplicate(source, candidates)
                if duplicate:
                    existing, score = duplicate
                    final.append(existing)
                    consumed.append(source)
                    c.execute('DELETE FROM media_uploads WHERE path=?', (uri,))
                    reused.append({'upload': uri, 'reused_path': existing,
                                   'similarity': score, 'threshold': 0.90,
                                   'method': 'rgb_rmse128_aspect_v1'})
                    continue
            stem = f'cus-{rn}-{pn}' if role == 'review' else f'product-{pn}'
            folder = 'cus_img' if role == 'review' else 'product_img'
            index = 1
            while True:
                # Additional pictures keep the exact same basename in numbered subfolders.
                subfolder = '' if index == 1 else f'{index}/'
                target_uri = f'../../{folder}/{subfolder}{stem}{source.suffix}'
                target = local_path(root, target_uri)
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with target.open('xb') as handle:
                        created.append(target)
                        handle.write(source.read_bytes())
                    break
                except FileExistsError:
                    index += 1
            final.append(target_uri)
            consumed.append(source)
            c.execute('DELETE FROM media_uploads WHERE path=?', (uri,))
            if role == 'product':
                c.execute('INSERT INTO product_images VALUES(?,?)', (pid, target_uri))
        incoming[key] = list(dict.fromkeys(final))
    if not incoming['seller_product_uris']:
        raise ValueError('Cần ít nhất một ảnh sản phẩm. Ảnh review không bắt buộc.')
    incoming['has_media'] = bool(incoming['review_image_uris'])
    incoming['review_number'], incoming['product_number'] = rn, pn
    comparison = compare_images(incoming['review_image_uris'], incoming['seller_product_uris'], base_dir=Path(root)/'data/raw')
    incoming.update(image_comparison_status=comparison.status,
                    image_similarity_score=comparison.similarity_score,
                    image_comparison_model=comparison.model,
                    image_comparison_notes=comparison.note,
                    best_review_image_uri=None, best_seller_image_uri=None)
    for field, value in [('best_review_image_uri', comparison.best_review_image), ('best_seller_image_uri', comparison.best_seller_image)]:
        if value:
            incoming[field] = '../../' + Path(value).relative_to(Path(root).resolve()).as_posix()
