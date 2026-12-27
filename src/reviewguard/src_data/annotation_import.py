"""Read annotator workbooks and validate them against the project schemas."""
from __future__ import annotations

import csv
import json
import re
import math
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from reviewguard.models.taxonomy import AdjudicatedLabel, ReviewAnnotation
from reviewguard.src_data.schema import (
    NormalizedReviewRecord,
    RawReviewRecord,
    ReviewSource,
)

from reviewguard.src_data.workbook_headers import HEADER_MAP, OPTIONAL_ANNOTATION_HEADERS, SECOND_ANNOTATION_HEADERS, INPUT_ALIASES


_CANONICAL_TO_HEADER = dict(HEADER_MAP)
_CANONICAL_TO_HEADER.update(OPTIONAL_ANNOTATION_HEADERS)
_CANONICAL_TO_HEADER.update(SECOND_ANNOTATION_HEADERS)
_HEADER_TO_CANONICAL = {header: key for key, header in HEADER_MAP.items()}
_GENERATED_ID_RE = re.compile(r"^rv-(\d{6})-(qa|dt)-[YN]$")


@dataclass
class ImportIssue:
    row: int
    severity: str
    field: str
    message: str


@dataclass
class ImportResult:
    reviews: list[NormalizedReviewRecord] = field(default_factory=list)
    annotations: list[ReviewAnnotation] = field(default_factory=list)
    adjudications: list[AdjudicatedLabel] = field(default_factory=list)
    issues: list[ImportIssue] = field(default_factory=list)


def _value(row: dict[str, Any], key: str, *aliases: str) -> Any:
    for name in (key, *aliases, *INPUT_ALIASES.get(key, ())):
        for candidate in (name, _CANONICAL_TO_HEADER.get(name, name)):
            if candidate in row and row[candidate] is not None and str(row[candidate]).strip() != "":
                return row[candidate]
    return None


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _normalize_text(value: str) -> str:
    import unicodedata

    return " ".join(unicodedata.normalize("NFC", value).split())


def _optional_text(value: Any) -> str | None:
    text = _text(value)
    return text or None


def _number(value: Any, *, integer: bool = False) -> int | float | None:
    if value is None or _text(value) == "":
        return None
    number = float(value)
    if not math.isfinite(number) or (integer and not number.is_integer()):
        raise ValueError(f"Expected a finite {'integer' if integer else 'number'}: {value!r}")
    return int(number) if integer else number


def _boolean(value: Any) -> bool | None:
    if value is None or _text(value) == "":
        return None
    if isinstance(value, bool):
        return value
    token = _text(value).casefold()
    if token in {"1", "true", "yes", "y", "có", "co", "đúng"}:
        return True
    if token in {"0", "false", "no", "n", "không", "khong", "sai"}:
        return False
    raise ValueError(f"không hiểu giá trị đúng/sai: {value!r}")


def _datetime(value: Any) -> Any:
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    text = _optional_text(value)
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        pass
    # The self-collected spreadsheet uses Vietnamese day/month ordering.
    for pattern in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, pattern)
        except ValueError:
            continue
    return text


def _list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if str(item).strip()]
    if str(value).strip().startswith("["):
        parsed = json.loads(str(value))
        if not isinstance(parsed, list):
            raise ValueError("Expected an image/subtype list")
        return [str(item).strip() for item in parsed if str(item).strip()]
    return [part.strip() for part in str(value).replace("|", ";").split(";") if part.strip()]


def _source(value: Any) -> str:
    token = _text(value).casefold()
    if "vimrhp" in token:
        return "vimrhp"
    if "vispam" in token:
        return "vispamreviews"
    if "self_collected" in token or "self-collected" in token or "tự thu thập" in token or "tu thu thap" in token:
        return "self_collected"
    return {
        "tự thu thập": "self_collected",
        "tu thu thap": "self_collected",
        "self collected": "self_collected",
        "vispamreviews": "vispamreviews",
        "không rõ": "unknown",
        "khong ro": "unknown",
        "": "unknown",
    }.get(token, token)


def _base_payload(
    row: dict[str, Any], confirmed_text: str, default_source: str | None = None,
) -> dict[str, Any]:
    image_paths = _list(_value(row, "review_image_uris", "review_image_paths", "Ảnh review"))
    seller_paths = _list(_value(row, "seller_product_uris", "seller_image_paths", "Ảnh sản phẩm"))
    source_value = _value(row, "source") or default_source or "unknown"
    source_label = _optional_text(_value(row, "source_label"))
    if source_label is None and any(key in row for key in ("Label", "SpamLabel")):
        source_label = json.dumps({key: row[key] for key in ("Label", "SpamLabel") if key in row}, ensure_ascii=False)
    return {
        "review_id": _text(_value(row, "review_id")),
        "review_text": confirmed_text,
        "star_rating": _number(_value(row, "star_rating", "rating"), integer=True),
        "posted_at": _datetime(_value(row, "posted_at", "Thời gian đăng đánh giá")),
        "collection_date": _datetime(_value(row, "collection_date")),
        "review_number": _number(_value(row, "review_number"), integer=True),
        "product_number": _number(_value(row, "product_number"), integer=True),
        "product_id": _optional_text(_value(row, "product_id")),
        "product_name": _optional_text(_value(row, "product_name")),
        "source_url": _optional_text(_value(row, "source_url")),
        "variant_id": _optional_text(_value(row, "variant_id")),
        "seller_id": _optional_text(_value(row, "seller_id")),
        "reviewer_id_hash": _optional_text(_value(row, "reviewer_id_hash", "reviewer_hash")),
        "helpful_votes": _number(_value(row, "helpful_votes"), integer=True),
        "has_media": _boolean(_value(row, "has_media")),
        "review_image_uris": image_paths,
        "seller_product_uris": seller_paths,
        "image_comparison_status": _optional_text(_value(row, "image_comparison_status")) or "not_checked",
        "image_similarity_score": _number(_value(row, "image_similarity_score")),
        "best_review_image_uri": _optional_text(_value(row, "best_review_image_uri", "best_review_image")),
        "best_seller_image_uri": _optional_text(_value(row, "best_seller_image_uri", "best_seller_image")),
        "image_comparison_model": _optional_text(_value(row, "image_comparison_model")),
        "image_comparison_notes": _optional_text(_value(row, "image_comparison_notes")),
        "source": _source(source_value),
        "platform": _optional_text(_value(row, "platform")),
        "source_dataset": _optional_text(_value(row, "source_dataset")),
        "source_label": source_label,
        "source_record_id": _optional_text(_value(row, "source_record_id")),
        "original_split": _optional_text(_value(row, "original_split")),
    }


def _issues_from_validation(row_number: int, exc: ValidationError) -> list[ImportIssue]:
    return [
        ImportIssue(row_number, "error", ".".join(str(part) for part in item["loc"]), item["msg"])
        for item in exc.errors()
    ]


def import_rows(
    rows: list[dict[str, Any]], *, generate_missing_ids: bool = False,
    default_category: str | None = None, default_source: str | None = None,
) -> ImportResult:
    """Map localized workbook rows into Pydantic review and annotation objects."""
    result = ImportResult()
    review_by_id: dict[str, NormalizedReviewRecord] = {}
    annotation_ids: set[str] = set()
    adjudicated_ids: set[str] = set()

    indexed_rows = [
        (row_number, dict(row))
        for row_number, row in enumerate(rows, start=2)
        if any(_text(value) for key, value in row.items() if key is not None)
    ]

    # A wide CSV has one review with two independent annotations. Expand only
    # internally, retaining the physical CSV row number for validation messages.
    expanded = []
    for row_number, row in indexed_rows:
        expanded.append((row_number, row))
        if any(_value(row, key) is not None for key in SECOND_ANNOTATION_HEADERS):
            if not _value(row, 'second_main_label') or not _value(row, 'second_annotator_id'):
                result.issues.append(ImportIssue(row_number, 'error', 'second_annotation', 'Nhãn người thứ hai cần nhãn chính và mã người gán nhãn.'))
                continue
            other = dict(row)
            for key in ['main_label', 'sub_labels', 'annotator_id', 'annotator_confidence', 'notes', 'guideline_version']:
                other.pop(key, None)
                other.pop(HEADER_MAP[key], None)
                other[key] = _value(row, 'second_' + key)
            for key, header in OPTIONAL_ANNOTATION_HEADERS.items():
                other.pop(key, None)
                other.pop(header, None)
            expanded.append((row_number, other))
    indexed_rows = expanded

    used_ids = {
        _text(_value(row, "review_id"))
        for _, row in indexed_rows
        if _text(_value(row, "review_id"))
    }
    next_id_number = max(
        (int(match.group(1)) for value in used_ids if (match := _GENERATED_ID_RE.fullmatch(value))),
        default=0,
    )

    for row_number, row in indexed_rows:
        confirmed_text = _text(_value(row, "review_text", "text", "review"))
        try:
            payload = _base_payload(row, confirmed_text, default_source=default_source)
        except (ValueError, TypeError) as exc:
            result.issues.append(ImportIssue(row_number, "error", "review", str(exc)))
            continue
        review_id = payload["review_id"]
        if not review_id:
            if not generate_missing_ids:
                result.issues.append(ImportIssue(row_number, "error", "review_id", "Thiếu mã đánh giá."))
                continue
            category = _text(_value(row, "product_category", "Loại mặt hàng", "category")) or _text(default_category)
            category_codes = {
                "qa": "qa", "quần áo": "qa", "điện tử": "dt", "dt": "dt",
            }
            category_code = category_codes.get(category.casefold())
            if not category_code:
                result.issues.append(ImportIssue(
                    row_number, "error", "product_category",
                    "Thiếu/không rõ loại hàng. Truyền --category qa|dt hoặc điền cột Loại mặt hàng.",
                ))
                continue
            image_code = "Y" if payload["review_image_uris"] else "N"
            while True:
                next_id_number += 1
                generated_id = f"rv-{next_id_number:06d}-{category_code}-{image_code}"
                if generated_id not in used_ids:
                    break
            review_id = generated_id
            payload["review_id"] = review_id
            row["review_id"] = review_id
            used_ids.add(review_id)
            result.issues.append(ImportIssue(
                row_number, "info", "review_id",
                f"Tạm tạo mã {review_id} trong dữ liệu xuất; CSV nguồn không bị sửa. Mã Y/N phản ánh ảnh review có đường dẫn được ghi trong CSV.",
            ))

        # Carry source columns used by the localized CSV into canonical payload parsing.
        if payload["review_image_uris"] and not payload["has_media"]:
            payload["has_media"] = True

        try:
            raw = RawReviewRecord.model_validate(payload)
            normalized = NormalizedReviewRecord(
                **raw.model_dump(exclude={"review_text"}),
                review_text_raw=confirmed_text,
                review_text_normalized=_normalize_text(confirmed_text),
            )
            prior = review_by_id.get(review_id)
            if prior and prior.model_dump() != normalized.model_dump():
                result.issues.append(ImportIssue(
                    row_number, "error", "review_id",
                    "Mã review lặp nhưng thông tin review khác nhau; cần tách/sửa trước khi nhập.",
                ))
                continue
            review_by_id[review_id] = normalized
        except (ValidationError, ValueError, TypeError) as exc:
            if isinstance(exc, ValidationError):
                result.issues.extend(_issues_from_validation(row_number, exc))
            else:
                result.issues.append(ImportIssue(row_number, "error", "review", str(exc)))
            continue

        main_label = _optional_text(_value(row, "main_label"))
        annotator_id = _optional_text(_value(row, "annotator_id"))
        if main_label:
            try:
                if not annotator_id:
                    raise ValueError("Có nhãn nhưng thiếu mã người gán nhãn.")
                sub_labels = _list(_value(row, "sub_labels"))
                annotation_id = f"{review_id}:{annotator_id}"
                if annotation_id in annotation_ids:
                    raise ValueError("Một annotator có nhiều annotation trùng review_id.")
                annotation = ReviewAnnotation.model_validate({
                    "annotation_id": annotation_id,
                    "review_id": review_id,
                    "main_label": main_label.casefold(),
                    "sub_labels": [token.casefold() for token in sub_labels],
                    "image_status": payload["image_comparison_status"],
                    "annotator_id": annotator_id,
                    "guideline_version": _text(_value(row, "guideline_version")) or "v2.0",
                    "annotator_confidence": _number(_value(row, "annotator_confidence")),
                    "notes": _optional_text(_value(row, "notes")),
                })
                result.annotations.append(annotation)
                annotation_ids.add(annotation_id)
            except (ValidationError, ValueError, TypeError) as exc:
                if isinstance(exc, ValidationError):
                    result.issues.extend(_issues_from_validation(row_number, exc))
                else:
                    result.issues.append(ImportIssue(row_number, "error", "annotation", str(exc)))

        final_label = _optional_text(_value(row, "adjudicated_label"))
        adjudicator_id = _optional_text(_value(row, "adjudicator_id"))
        if final_label:
            try:
                if not adjudicator_id:
                    raise ValueError("Có nhãn phân xử nhưng thiếu mã người phân xử.")
                if review_id in adjudicated_ids:
                    raise ValueError("Review có nhiều nhãn phân xử; chỉ giữ một nhãn cuối.")
                adjudication = AdjudicatedLabel.model_validate({
                    "review_id": review_id,
                    "main_label": final_label.casefold(),
                    "sub_labels": [token.casefold() for token in _list(_value(row, "adjudicated_sub_labels"))],
                    "adjudicator_id": adjudicator_id,
                    "guideline_version": _text(_value(row, "guideline_version")) or "v2.0",
                    "notes": _optional_text(_value(row, "adjudication_notes")),
                })
                result.adjudications.append(adjudication)
                adjudicated_ids.add(review_id)
            except (ValidationError, ValueError, TypeError) as exc:
                if isinstance(exc, ValidationError):
                    result.issues.extend(_issues_from_validation(row_number, exc))
                else:
                    result.issues.append(ImportIssue(row_number, "error", "adjudication", str(exc)))

    result.reviews = list(review_by_id.values())
    return result


def read_annotation_file(path: str | Path, sheet_name: str = "reviews") -> list[dict[str, Any]]:
    """Read a CSV or XLSX exported from the team annotation sheet."""
    path = Path(path)
    if path.suffix.casefold() == ".csv":
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                sample = handle.read(8192)
                handle.seek(0)
                try:
                    # Review bodies contain commas, semicolons and embedded newlines.
                    # Detect the separator from the header, not a truncated review.
                    dialect = csv.Sniffer().sniff(sample.splitlines()[0], delimiters=",;\t")
                except csv.Error:
                    dialect = csv.excel
                reader = csv.DictReader(handle, delimiter=dialect.delimiter, quotechar='"', doublequote=True)
                headers = [name.strip() for name in (reader.fieldnames or [])]
                if not headers or any(not h for h in headers) or len(set(headers)) != len(headers):
                    raise ValueError("CSV requires unique, non-empty column headers.")
                reader.fieldnames = headers
                rows = list(reader)
                if any(None in row for row in rows):
                    raise ValueError("CSV contains rows with more cells than headers; check quoting/delimiter.")
                return rows
        except UnicodeDecodeError as exc:
            raise ValueError("CSV must use UTF-8. Re-export as CSV UTF-8; lost '?' characters cannot be recovered by changing encoding.") from exc
    if path.suffix.casefold() in {".xlsx", ".xlsm"}:
        from openpyxl import load_workbook

        wb = load_workbook(path, read_only=True, data_only=True)
        if sheet_name not in wb.sheetnames:
            raise ValueError(f"Không tìm thấy sheet {sheet_name!r}; các sheet có: {wb.sheetnames}")
        ws = wb[sheet_name]
        rows = ws.iter_rows(values_only=True)
        headers = next(rows, None)
        if not headers:
            return []
        keys = [str(value).strip() if value is not None else "" for value in headers]
        result = [dict(zip(keys, values)) for values in rows if any(value is not None for value in values)]
        wb.close()
        return result
    raise ValueError("Định dạng đầu vào phải là .csv, .xlsx hoặc .xlsm.")


def write_jsonl(path: str | Path, objects: list[Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for obj in objects:
            payload = obj.model_dump(mode="json") if hasattr(obj, "model_dump") else obj
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")

