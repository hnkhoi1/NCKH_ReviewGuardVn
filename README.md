> **Neon / Render:** SQL copy vào Neon: [sql/neon_schema.sql](sql/neon_schema.sql). Xem [hướng dẫn triển khai và chuyển dữ liệu](docs/NEON_DEPLOYMENT.md). Local vẫn dùng SQLite khi không đặt DATABASE_URL.

> **Ảnh cập nhật 27/12/2026:** review mới dùng mã `cus-<số review>-<số sản phẩm>`, ảnh sản phẩm dùng tên `product-<số sản phẩm>`. Ảnh review tùy chọn, ảnh sản phẩm bắt buộc (có thể dùng lại). Xem [hướng dẫn ảnh và kiểm thử](docs/IMAGE_COLLECTION.md).

> **Giao diện cập nhật 26/12/2026:** chạy `python scripts/serve_annotation.py`, mở http://127.0.0.1:8765. Đã bỏ hoàn toàn đăng nhập; chọn người gán nhãn trên thanh công cụ để giữ riêng hai bộ nhãn. Bỏ ô lý do/bằng chứng; chỉ có nút **Xuất Excel (.xlsx)**. Nhãn cuối vẫn cần người còn lại xác nhận đã đối chiếu nguồn. Khởi động lại server và Ctrl+F5 sau cập nhật.

# ReviewGuard VN

**Detecting Deceptive Reviews and Suspicious Review Patterns in Vietnamese E-Commerce**

## Tiến độ hiện tại — 22/12/2026

Đang ở giai đoạn **hoàn thiện quy tắc gán nhãn, taxonomy/schema và thu thập dữ liệu thủ công**. Có web dùng chung cho hai người gán nhãn, phân xử chéo và rà soát nhóm bằng quy tắc. Code huấn luyện và benchmark chưa triển khai ở giai đoạn này. Chưa có kết quả mô hình được xác nhận từ bộ dữ liệu tự thu thập.

| Hạng mục | Trạng thái |
|---|---|
| Guideline, taxonomy, schema | Có bản triển khai; cần kiểm chứng bằng gán nhãn thử và xử lý bất đồng |
| Dataset tự thu thập | Đang cần xác nhận lại nguồn/encoding/ảnh; chưa đủ cho thực nghiệm |
| Kiểm kê và chuẩn hóa | Đã xuất bản sao UTF-8, kiểm tra importer và giữ nguyên nguồn; xem báo cáo bên dưới |
| Ảnh review / ảnh sản phẩm | Đã có tệp trong `customer_img/`, `product_img/`; cần liên kết đúng từng review/biến thể |
| Workbook cho người gán nhãn | Có công cụ xuất, nhập và kiểm tra chất lượng |
| Đo đồng thuận người gán nhãn | Bước tiếp theo; chưa xem là hoàn tất |
| Web gán nhãn và rà soát nhóm | Chọn người gán nhãn, SQLite dùng chung, lịch sử, phân xử chéo; cảnh báo nhóm cần người quyết định |
| Huấn luyện, benchmark, fusion | Chưa triển khai ở giai đoạn hiện tại |


## Dữ liệu đang dùng — 22/12/2026

Chỉ giữ ba bộ dữ liệu chính trong `data/raw/`:

| Dataset | File | Trạng thái |
|---|---|---|
| ViMRHP | [ViMRHP.xlsx](data/raw/ViMRHP.xlsx) | Sheet `reviews`: 10.900 review; `source_records`: 11.009 bản ghi gốc. Cột `Trong mẫu 5000` xác định mẫu đã chọn. |
| ViSpamReviews | [dataset.xlsx](data/raw/dataset.xlsx) | Giữ nguyên nguồn: 19.869 dòng có nội dung và một dòng trống nội dung; nhãn nguồn chưa phải nhãn ReviewGuard. |
| Tự thu thập | [self_collected_merged.csv](data/raw/self_collected_merged.csv) | 3 review, giữ 2 annotation; 2 review còn lỗi dấu. Mục tiêu 300–500 review và ảnh. |

Đã bỏ các phiên bản cũ, bản xuất trùng và kết quả thử trong `data/raw/`, `data/interim/`. Giữ database `annotation_shared.sqlite3` cho review, nhãn và lịch sử web và các folder ảnh. File `~$dataset.xlsx`, nếu còn, là khóa Excel, không phải dataset.

Ngoại lệ ngày 22/12: `data/interim/dataset-audit-2026-12-19/normalized/ViMRHP_from_originals.csv` đang bị ứng dụng khác khóa nên chưa xóa được. Đây là bản cũ đã hợp nhất vào `ViMRHP.xlsx`, không dùng làm đầu vào mới. Xem [biên bản dọn](docs/DATA_CLEANUP_RESULT_2026-12-22.json).

Mẫu công khai 10.000 review (5.000 mỗi nguồn, ViMRHP gồm 229 sản phẩm) được giữ bằng danh sách ID trong [hồ sơ dọn dữ liệu](docs/DATA_CLEANUP_MANIFEST_2026-12-21.json), không cần giữ thêm một dataset trùng. Tái tạo khi cần:

```powershell
.\.venv\Scripts\python.exe scripts/prepare_research_pool.py --run-dir data/interim/public-pool
```

Đọc [quy trình thu thập và xử lý tiếp](docs/DATA_COLLECTION_WORKFLOW.md). Nút Xuất CSV cho Excel hợp nhất dữ liệu web vào CSV chuẩn, giữ review cũ ngoài web; CSV chưa tự nhập ngược vào database. Xem [mã tự động và nhãn hai người](docs/WEB_COLLECTION_CSV.md). Chưa chia tập hoặc huấn luyện.

## Bắt đầu ở đây: thứ tự thực nghiệm

Đọc [kế hoạch thực nghiệm đầy đủ](docs/EXPERIMENT_PLAN.md) và [báo cáo kiểm kê ngày 19/12/2026](docs/DATASET_AUDIT_2026-12-19.md).

| Thứ tự | Việc cần làm | Trạng thái |
|---|---|---|
| 1 | Kiểm kê, chuẩn hóa bản sao và kiểm tra nguồn | Đã chạy; còn cảnh báo cần xác nhận |
| 2 | Sửa/xác nhận encoding, ảnh, giờ đăng của tự thu thập; xác minh nhãn nguồn corpus | **Làm tiếp ngay** |
| 3 | Bổ sung gán nhãn mù, pilot 100–200 review, đo đồng thuận, khóa guideline | Chưa thực hiện |
| 4 | Gán nhãn độc lập chính thức, phân xử, gán nhãn nhóm riêng | Chưa hoàn tất |
| 5 | Khóa split theo sản phẩm, rà soát trùng và rò rỉ | Chưa thực hiện |
| 6 | Chạy TF-IDF + LR/SVM và PhoBERT, đối chứng metadata | Chưa thực hiện |
| 7 | Cải tiến bằng ngữ cảnh nhóm, fusion OOF và ablation | Chưa thực hiện |
| 8 | Test độc lập, test ngoài nguồn, khoảng tin cậy, phân tích lỗi và báo cáo | Chưa thực hiện |

## Kiểm kê và nhập dữ liệu

Các snapshot ngày 19–20/12 đã được dọn sau hợp nhất; báo cáo cũ chỉ là lịch sử. Nguồn đang dùng và cách tái tạo mẫu nằm ở [data/README.md](data/README.md). ViSpamReviews thiếu mã sản phẩm/shop/thời gian nên dùng nhánh văn bản; ViMRHP hỗ trợ phân tích nhóm nhưng nhãn helpfulness không phải nhãn đáng tin cậy.

Để kiểm kê lại, tạo một thư mục đầu ra mới:

```powershell
.\.venv\Scripts\python.exe scripts/audit_datasets.py --output-dir data/interim/dataset-audit-next
```

Các cột làm việc theo [hướng dẫn điền](docs/huong-dan-dien-self-collected-dataset-vi-v2.md) và [guideline](docs/guildeline-data-labeling-v2.md). Khi mở CSV trong Excel, nhập ID như text và lưu CSV UTF-8. Không dùng công cụ chuẩn hóa nguồn để ghi đè file đã gán nhãn.

## Bản đồ thư mục

| Thư mục | Vai trò hiện tại |
|---|---|
| `data/raw/` | Dữ liệu nguồn; không tự ghi đè khi thử code |
| `data/interim/` | Workbook gán nhãn và kết quả kiểm tra trung gian |
| `cus_img/`, `product_img/` | Ảnh mới; `customer_img/` được giữ cho dữ liệu cũ |
| `docs/` | Guideline, hướng dẫn nhập, chính sách dữ liệu, lộ trình |
| `scripts/` | Kiểm kê/chuẩn hóa dữ liệu, gán mã, xử lý ảnh, nhập/xuất nhãn và server web |
| `src/reviewguard/models/taxonomy.py` | Định nghĩa nhãn và ràng buộc; không phải mô hình đã huấn luyện |
| `src/reviewguard/src_data/` | Schema, ánh xạ cột, đọc dữ liệu, kiểm tra chất lượng |
| `img_processed/` | Công cụ đối chiếu ảnh tùy chọn, không dùng screenshot/OCR |
| `tests/` | Kiểm tra luồng dữ liệu và gán nhãn hiện tại |
| `app/` | Web gán nhãn dùng chung, mở trực tiếp trên localhost |
| `configs/`, `notebooks/` | Giữ khung cho thực nghiệm sau |
| `src/reviewguard/patterns/`, `evaluation/`, `explain/` | Giữ package cho các giai đoạn sau |
| `results/`, `mlflow.db` | Kết quả thử nghiệm cũ được giữ; không đại diện tiến độ hiện tại |

Các folder gốc được đối chiếu với GitHub HEAD `f419532d7d4007627abedef8538a7b6da2f71d94` và giữ nguyên. Danh sách file bỏ và giới hạn khôi phục ở [CLEANUP.md](docs/CLEANUP.md).

## Chạy ở PowerShell

```powershell
$env:PYTHONIOENCODING="utf-8"
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe scripts/assign_review_ids.py --category qa
.\.venv\Scripts\python.exe scripts/export_annotation_template.py data/raw/self_collected_merged.csv --output data/interim/annotation-queue.xlsx --generate-missing-ids --category qa --source self_collected
```

Lệnh gán mã mặc định chỉ xem trước; chỉ thêm `--write` khi muốn ghi mã vào CSV nguồn. Đóng workbook trong Excel trước khi xuất. Mã tạo trong workbook cần được giữ ổn định giữa các lượt gán nhãn; không tạo lại các batch độc lập rồi ghép khi có mã trùng.

Mở `annotation-queue.xlsx`, điền nhãn chính, nhãn phụ nếu cần, mã người gán nhãn, độ tự tin và lý do. Sau đó:

```powershell
$env:PYTHONIOENCODING="utf-8"
.\.venv\Scripts\python.exe scripts/import_annotations.py data/interim/annotation-queue.xlsx --output-dir data/interim/annotation-import
.\.venv\Scripts\python.exe -m pytest -q
```

Đọc `quality_report.json`; `reviews.jsonl` chứa dữ liệu hợp lệ, `annotations.jsonl` chứa nhãn đã nhập, `adjudications.jsonl` chứa quyết định phân xử. Nhập thành công không có nghĩa review đã được xác minh là thật. Workbook chưa gán nhãn sẽ cho 0 annotations.

## Ảnh là phần mở rộng

Đề cương đã ký, mục 4 (trang 3), loại ảnh/video khỏi phạm vi. Trọng tâm đề tài là **nội dung + pattern theo nhóm**. Giữ ảnh theo hướng phát triển hiện tại nhưng cần thống nhất thay đổi phạm vi với giảng viên trước khi đưa ảnh vào đóng góp chính và nhãn chuẩn của thí nghiệm theo đề cương.

CSV lưu đường dẫn, không nhúng ảnh. Ví dụ đường dẫn tương đối từ `data/raw/`: `../../customer_img/cus_1.webp` và `../../product_img/product_1.webp`. Chỉ liên kết khi đã xác nhận đúng review, sản phẩm và biến thể.

```powershell
$env:PYTHONIOENCODING="utf-8"
.\.venv\Scripts\python.exe -m pip install -r img_processed/requirements.txt
.\.venv\Scripts\python.exe scripts/compare_review_images.py data/raw/self_collected_merged.csv --output data/interim/image-check.csv
```

Đây là bảng bằng chứng ảnh riêng. Không tự đổi nhãn vì điểm giống/khác; không dùng điểm này làm xác suất review thật/giả. Các đường dẫn tương đối trong bản CSV sao chép phải được điều chỉnh nếu đổi thư mục chứa CSV.


## Công cụ nhập nhanh trên trình duyệt

**Làm việc hai người:** chạy `scripts/serve_annotation.py`, mở http://127.0.0.1:8765, chọn người gán nhãn trên thanh công cụ. Xem [hướng dẫn thu thập, phân xử và kiểm thử](app/collection/SHARED.md).

Các file HTML mở trang chủ của server; không còn chế độ đăng nhập, tạo tài khoản hoặc đặt lại mật khẩu. SQLite giữ dữ liệu và lịch sử. Google Sheets chưa được kết nối trực tiếp.

## Cập nhật web thu thập — 23/12/2026

Không nhập tay mã shop/sản phẩm. Chọn sản phẩm có sẵn hoặc nhập tên + link Shopee đầy đủ; server tự cấp mã nội bộ duy nhất, giữ chung mã cho review cùng sản phẩm. CSV xuất UTF-8 BOM, một dòng/review, hai bộ nhãn và nhãn phân xử riêng. Xem [cách chuyển dữ liệu cũ và khởi động lại](docs/WEB_COLLECTION_CSV.md).

Cập nhật 25/12/2026: nút **Xuất Excel (.xlsx)** tải trực tiếp workbook Unicode, giữ nhãn cả hai người và nhãn cuối. Không cần xuất CSV rồi chuyển đổi; nút Excel không ghi đè CSV chuẩn. Khởi động lại server và tải lại trang để thấy nút mới.
