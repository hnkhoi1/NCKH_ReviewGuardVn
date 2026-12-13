# Bản đồ dự án ReviewGuard VN

## Phần có thể chạy

| Trách nhiệm | Đường dẫn | Cách kiểm tra |
| --- | --- | --- |
| Tạo mẫu tổng hợp | `scripts/make_sample_data.py` | Tạo lại CSV với xuống dòng LF và so sánh bằng Git |
| Chia tập theo sản phẩm | `src/reviewguard/data.py` | Kiểm tra giao giữa tập mã sản phẩm train và test |
| Kiểm tra cấu trúc dữ liệu | `src/reviewguard/src_data/schema.py` | `python -m pytest -q tests/test_schema.py` |
| Nhãn và kiểu cụm | `src/reviewguard/models/taxonomy.py` | Dùng chung kiểu dữ liệu trong package `reviewguard` |
| Phân loại văn bản | `src/reviewguard/models/baseline.py` | Chạy [cấu hình mẫu](../configs/baseline_tfidf_lr.yaml) bằng `scripts/train_baseline.py` |
| Chỉ số và lưu thí nghiệm | `src/reviewguard/evaluation/metrics.py`, `src/reviewguard/tracking.py` | Xem run, tham số, metric, mã commit, mã băm và YAML trong MLflow |
| Kiểm tra trước khi gộp | `.github/workflows/ci.yml` | Dùng dữ liệu tổng hợp và CPU, không cần tệp Excel thật |

## Các hướng tiếp theo

Nhánh dưới đây là ví dụ. Tạo từng nhánh từ `main` khi nhóm nhận việc. Không cần tạo sẵn nhánh rỗng.

| Nhiệm vụ | Nhánh gợi ý | Kết quả có thể kiểm tra |
| --- | --- | --- |
| Đối chiếu tài liệu | `docs/literature-survey` | Mã BM02, nguồn và giới hạn trong `docs/literature/` |
| Làm sạch và ánh xạ nhãn | `feature/vispam-mapping` | Mã chuyển đổi trong `src/reviewguard/src_data/`, kiểm thử bằng mẫu giả lập |
| Thu thập có kiểm soát | `feature/review-scraper` | Kiểm thử bộ đọc bằng dữ liệu giả, đầu ra thật lưu cục bộ |
| Phân tích cụm | `feature/review-patterns` | Dữ liệu theo thời gian, ví dụ có cụm và không có cụm trong `patterns/` |
| So sánh mô hình | `experiment/phobert` | Cùng cách chia tập, cấu hình và run riêng, báo cáo macro-F1 |
| Đối chiếu ảnh | `feature/vision` | [Thiết kế ảnh](../img_processed/README.md), mã dự kiến ở `src/reviewguard/vision/` |
| Giải thích và demo | `feature/review-demo` | `src/reviewguard/explain/` và `app/`, ví dụ tổng hợp |

## Các quyết định nghiên cứu cần thống nhất

- [Hướng dẫn nhãn v2](guideline-taxonomy-v2.md) mô tả năm nhóm nội dung. Schema hiện có ba trạng thái chính và nhiều nhãn phụ. Hai bạn cần lập bảng ánh xạ, quyết định cách xử lý `uncertain` và trường hợp nhiều nhãn trước khi huấn luyện trên dữ liệu thật.
- File Excel cũ có các cột Rating, Comment, Label và SpamLabel. Cấu hình mẫu dùng `text`, `label` và `product_id`. Không tự tạo mã sản phẩm giả để báo cáo rằng đã chia theo sản phẩm. Ghi rõ cách chia nếu nguồn thiếu khóa.
- Mã sản phẩm khác nhau vẫn có thể chứa văn bản trùng. Đo thêm mức trùng câu trước khi diễn giải F1. Các ngưỡng trong hướng dẫn cần được kiểm định trên dữ liệu gán nhãn.
- Kết quả trên dữ liệu tổng hợp chỉ kiểm tra luồng chương trình. Quyết định về nhãn, ngưỡng và dữ liệu thật được ghi trong PR riêng kèm căn cứ.

Xem [quy trình Git](../CONTRIBUTING.md) và [chính sách dữ liệu](DATA_POLICY.md).
