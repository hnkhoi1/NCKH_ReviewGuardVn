"""Compare locally linked review photos with product/shop reference photos in a CSV."""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from reviewguard.image_compare import compare_images
from reviewguard.src_data.annotation_import import read_annotation_file


REVIEW_IMAGE_COLUMNS = ("Ảnh review", "Đường dẫn ảnh review", "review_image_uris", "review_image_paths")
PRODUCT_IMAGE_COLUMNS = ("Ảnh sản phẩm", "Đường dẫn ảnh sản phẩm/shop", "seller_product_uris", "seller_image_paths")
OUTPUT_COLUMNS = (
    "Trạng thái đối chiếu ảnh",
    "Điểm tương đồng ảnh",
    "Ảnh review khớp nhất",
    "Ảnh tham chiếu shop khớp nhất",
    "Mô hình so sánh ảnh",
    "Ghi chú so sánh ảnh",
)


def _first(row: dict[str, Any], columns: tuple[str, ...]) -> str:
    for column in columns:
        value = row.get(column)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def _paths(value: str) -> list[str]:
    if not value:
        return []
    if value.startswith("["):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return [str(item).strip() for item in parsed if str(item).strip()]
        except json.JSONDecodeError:
            pass
    return [part.strip() for part in value.replace("|", ";").split(";") if part.strip()]


def _is_empty(row: dict[str, Any]) -> bool:
    return not any(str(value or "").strip() for value in row.values())


def compare_csv(input_path: Path, output_path: Path) -> dict[str, int]:
    if input_path.resolve() == output_path.resolve():
        raise ValueError("Chọn file đầu ra khác file nguồn.")
    if input_path.suffix.lower() == '.xlsx':
        loaded = read_annotation_file(input_path)
        headers = list(loaded[0]) if loaded else []
        rows = [(line, row) for line, row in enumerate(loaded, start=2) if not _is_empty(row)]
    else:
        with input_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                raise ValueError("CSV does not contain a header row.")
            headers = list(reader.fieldnames)
            rows = [(line, row) for line, row in enumerate(reader, start=2) if not _is_empty(row)]

    for column in (*OUTPUT_COLUMNS, "Dòng nguồn"):
        if column not in headers:
            headers.append(column)

    counts: Counter[str] = Counter()
    results = []
    for source_line, row in rows:
        review_paths = _paths(_first(row, REVIEW_IMAGE_COLUMNS))
        product_paths = _paths(_first(row, PRODUCT_IMAGE_COLUMNS))
        result = compare_images(review_paths, product_paths, base_dir=input_path.parent)
        row["Dòng nguồn"] = str(source_line)
        row["Trạng thái đối chiếu ảnh"] = result.status
        row["Điểm tương đồng ảnh"] = "" if result.similarity_score is None else result.similarity_score
        row["Ảnh review khớp nhất"] = os.path.relpath(result.best_review_image, output_path.parent).replace("\\", "/") if result.best_review_image else ""
        row["Ảnh tham chiếu shop khớp nhất"] = os.path.relpath(result.best_seller_image, output_path.parent).replace("\\", "/") if result.best_seller_image else ""
        row["Mô hình so sánh ảnh"] = result.model
        row["Ghi chú so sánh ảnh"] = result.note
        # Preserve readable references when the enriched workbook is written elsewhere.
        for key in (*REVIEW_IMAGE_COLUMNS, *PRODUCT_IMAGE_COLUMNS):
            if row.get(key):
                paths = _paths(str(row[key]))
                row[key] = ';'.join(uri if uri.startswith(('http://','https://','file://')) else
                                    os.path.relpath((input_path.parent / uri).resolve(), output_path.parent).replace('\\','/')
                                    for uri in paths)
        counts[result.status] += 1
        results.append(row)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.suffix.lower() == '.xlsx':
        from openpyxl import Workbook
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = 'reviews'
        sheet.append(headers)
        for row in results:
            sheet.append([row.get(key) for key in headers])
        for row in sheet:
            for cell in row:
                if isinstance(cell.value, str):
                    cell.data_type = 's'
                    cell.number_format = '@'
        sheet.freeze_panes = 'A2'
        sheet.auto_filter.ref = sheet.dimensions
        workbook.save(output_path)
        workbook.close()
    else:
        with output_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=headers, extrasaction="ignore", lineterminator="\n")
            writer.writeheader()
            writer.writerows(results)
    return {"records": len(results), **dict(counts)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="CSV/XLSX with linked local image paths")
    parser.add_argument(
        "--output", type=Path, required=True,
        help="Write an enriched copy; the source file is never modified.",
    )
    args = parser.parse_args()
    summary = compare_csv(args.input, args.output)
    print(json.dumps({"output": str(args.output), **summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
