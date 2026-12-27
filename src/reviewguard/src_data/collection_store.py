"""Stable internal identities and one-row-per-review UTF-8 collection exports."""
from __future__ import annotations

import csv
import io
import json
import os
import re
import secrets
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from .workbook_headers import HEADER_MAP, OPTIONAL_ANNOTATION_HEADERS, SECOND_ANNOTATION_HEADERS
from .annotation_import import _value

EXPORT_HEADERS = dict(HEADER_MAP, **SECOND_ANNOTATION_HEADERS, **OPTIONAL_ANNOTATION_HEADERS)
EXPORT_HEADERS.update(product_id='Mã sản phẩm nội bộ', seller_id='Mã shop nội bộ')


def initialize_catalog(connection):
    connection.executescript('''
    CREATE TABLE IF NOT EXISTS collection_shops(id TEXT PRIMARY KEY, identity TEXT UNIQUE NOT NULL);
    CREATE TABLE IF NOT EXISTS collection_products(
        id TEXT PRIMARY KEY, identity TEXT UNIQUE NOT NULL, seller_id TEXT NOT NULL,
        name TEXT NOT NULL, source_url TEXT NOT NULL, platform TEXT NOT NULL);
    ''')


def random_id(connection, table):
    if table not in {'collection_products', 'collection_shops'}:
        raise ValueError('Unknown catalog.')
    for _ in range(100):
        value = str(1_000_000_000 + secrets.randbelow(9_000_000_000))
        if not connection.execute(f'SELECT 1 FROM {table} WHERE id=?', (value,)).fetchone():
            return value
    raise ValueError('Không cấp được mã duy nhất; hãy thử lại.')


def resolve_product(connection, *, existing_id=None, source_url='', name=''):
    """Caller holds BEGIN IMMEDIATE: creation/deduplication is serialized."""
    if existing_id:
        record = connection.execute('SELECT * FROM collection_products WHERE id=?', (existing_id,)).fetchone()
        if not record:
            raise ValueError('Sản phẩm chưa tồn tại. Tải lại danh sách.')
        return dict(record)
    url = urlparse(source_url.strip())
    if url.scheme not in {'http', 'https'} or url.hostname not in {'shopee.vn', 'www.shopee.vn'} or url.username or url.password:
        raise ValueError('Sản phẩm mới cần link Shopee đầy đủ; không dùng link rút gọn.')
    match = re.search(r'/product/(\d+)/(\d+)(?:/|$)', url.path) or re.search(r'-i\.(\d+)\.(\d+)(?:/|$)', url.path)
    if not match:
        raise ValueError('Không nhận diện được sản phẩm trong link Shopee.')
    shop, product = match.groups()
    identity = f'shopee:{shop}:{product}'
    record = connection.execute('SELECT * FROM collection_products WHERE identity=?', (identity,)).fetchone()
    if record:
        return dict(record)
    shop_identity = 'shopee:' + shop
    seller = connection.execute('SELECT id FROM collection_shops WHERE identity=?', (shop_identity,)).fetchone()
    seller_id = seller['id'] if seller else random_id(connection, 'collection_shops')
    if not seller:
        connection.execute('INSERT INTO collection_shops VALUES (?,?)', (seller_id, shop_identity))
    row = dict(id=random_id(connection, 'collection_products'), identity=identity, seller_id=seller_id,
               name=name.strip() or 'Sản phẩm Shopee ' + product,
               source_url=f'https://shopee.vn/product/{shop}/{product}', platform='shopee')
    connection.execute('INSERT INTO collection_products VALUES (:id,:identity,:seller_id,:name,:source_url,:platform)', row)
    return row


def product_fields(product):
    return dict(product_id=product['id'], seller_id=product['seller_id'], product_name=product['name'],
                source_url=product['source_url'], platform=product['platform'])


def export_record(doc):
    record = dict(doc['review'])
    people = sorted(doc['annotations'], key=lambda person: (person != doc['collector'], person))
    if len(people) > 2:
        raise ValueError('Review có hơn hai người gán nhãn; không xuất thiếu annotation.')
    for index, person in enumerate(people):
        annotation = doc['annotations'][person]['label']
        prefix = 'second_' if index else ''
        for key in ['main_label', 'sub_labels', 'annotator_id', 'annotator_confidence', 'notes', 'guideline_version']:
            record[prefix + key] = annotation.get(key)
    if doc.get('final'):
        label = doc['final']['label']
        record.update(adjudicated_label=label['main_label'], adjudicated_sub_labels=label['sub_labels'],
                      adjudicator_id=label['adjudicator_id'], adjudication_notes=label.get('notes'))
    return record


def canonical_csv_rows(path):
    if not path.exists():
        return []
    with path.open(encoding='utf-8-sig', newline='') as handle:
        rows = list(csv.DictReader(handle))
    if any(None in row for row in rows):
        raise ValueError('CSV có dòng sai số cột; chưa ghi đè.')
    return [{key: _value(row, key) for key in EXPORT_HEADERS} for row in rows]


def collection_csv(records):
    output = io.StringIO(newline='')
    writer = csv.DictWriter(output, fieldnames=list(EXPORT_HEADERS.values()))
    writer.writeheader()
    for record in records:
        row = {}
        for key, header in EXPORT_HEADERS.items():
            value = record.get(key)
            row[header] = ';'.join(map(str, value)) if isinstance(value, list) else (value if value is not None else '')
        writer.writerow(row)
    return '\ufeff' + output.getvalue()


def write_atomic(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, suffix='.tmp')
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8', newline='') as handle:
            handle.write(content)
        try:
            os.replace(temporary, path)
        except PermissionError as exc:
            raise ValueError(f'Không thể cập nhật {path.name}. Hãy đóng file trong Excel/ứng dụng đang mở và kiểm tra quyền ghi, rồi thử lại. Bản cũ vẫn được giữ.') from exc
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def merged_records(path, docs):
    records = canonical_csv_rows(path)
    by_id = {}
    for record in records:
        rid = record.get('review_id')
        if not rid or rid in by_id:
            raise ValueError('CSV chuẩn có mã review trống/trùng; cần đối chiếu trước khi xuất.')
        by_id[rid] = record
    for doc in docs:
        by_id[doc['id']] = export_record(doc)
    return list(by_id.values()), records


def merged_export(path, docs):
    records, previous = merged_records(path, docs)
    return collection_csv(records), previous


def collection_xlsx(records):
    """Return a Unicode XLSX download; identifiers and review text stay literal."""
    from openpyxl import Workbook
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'reviews'
    sheet.freeze_panes = 'A2'
    sheet.append(list(EXPORT_HEADERS.values()))
    numeric = {'review_number', 'product_number', 'star_rating', 'helpful_votes', 'image_similarity_score',
               'annotator_confidence', 'second_annotator_confidence'}
    for index, record in enumerate(records, start=2):
        for column, (key, header) in enumerate(EXPORT_HEADERS.items(), start=1):
            value = record.get(key)
            if isinstance(value, list):
                value = ';'.join(map(str, value))
            if value is None or value == '':
                continue
            if key in numeric:
                import math
                value = float(value)
                if not math.isfinite(value):
                    raise ValueError(f'Dòng {index}, {header}: số không hợp lệ.')
            elif not isinstance(value, bool):
                value = str(value).replace('\r\n', '\n').replace('\r', '\n')
                if ILLEGAL_CHARACTERS_RE.search(value) or len(value.encode('utf-16-le')) // 2 > 32767:
                    raise ValueError(f'Dòng {index}, {header}: nội dung vượt giới hạn ô hoặc chứa ký tự Excel không hỗ trợ; chưa xuất để tránh mất dữ liệu.')
            cell = sheet.cell(index, column, value)
            if isinstance(value, str):
                cell.data_type = 's'  # Never interpret collected text as an Excel formula.
                cell.number_format = '@'
            cell.font = Font(name='Calibri', size=11)
            cell.alignment = Alignment(vertical='top', wrap_text=True)
    for column, (key, _) in enumerate(EXPORT_HEADERS.items(), start=1):
        cell = sheet.cell(1, column)
        color = 'E2F0D9' if key.startswith('second_') else 'FFF2CC' if key in OPTIONAL_ANNOTATION_HEADERS else 'D9EAF7'
        cell.fill = PatternFill('solid', fgColor=color)
        cell.font = Font(name='Calibri', size=11, bold=True)
        cell.alignment = Alignment(wrap_text=True, vertical='center')
        sheet.column_dimensions[get_column_letter(column)].width = 65 if key == 'review_text' else 45 if 'notes' in key or 'uris' in key else 25
    sheet.row_dimensions[1].height = 48
    sheet.auto_filter.ref = sheet.dimensions
    output = io.BytesIO()
    workbook.save(output)
    workbook.close()
    return output.getvalue()
