# Thu thập và xử lý dữ liệu sau dọn thư mục

## Ba bộ dữ liệu chính

| File trong `data/raw/` | Nội dung |
|---|---|
| `ViMRHP.xlsx` | `reviews`: 10.900 review chuẩn hóa; cột `Trong mẫu 5000` chọn 5.000 review thuộc 229 sản phẩm. `source_records`: toàn bộ 11.009 bản ghi nguồn; mỗi ô dùng JSON bảo toàn kiểu dữ liệu. |
| `dataset.xlsx` | ViSpamReviews theo xác nhận của người dùng; giữ nguyên các sheet và nhãn nguồn. Có 19.869 dòng có nội dung, một dòng trống nội dung. Mẫu 5.000 lấy từ `Sheet3`. |
| `self_collected_merged.csv` | CSV UTF-8 BOM; 3 review, 2 annotation cũ được giữ. Hai review còn lỗi dấu cần đối chiếu nguồn, chưa dùng thực nghiệm. |

ViMRHP loại 63 bản lặp và 46 bản xung đột (23 ID) khỏi bảng làm việc, nhưng giữ chúng trong sheet nguồn để đối chiếu. Helpfulness không phải nhãn thật/giả. Nhãn nguồn ViSpamReviews cũng chưa tự ánh xạ thành nhãn ReviewGuard.

Danh sách 5.000 ID mỗi nguồn, checksum và hồ sơ phục hồi nằm trong `DATA_CLEANUP_MANIFEST_2026-12-21.json`. Các bản xuất và snapshot trung gian cũ được bỏ; có thể tái tạo mẫu 10.000 khi cần.

ViSpamReviews được giữ nguyên từng byte trong Excel nguồn. Khi tái tạo CSV, kiểu xuống dòng/khoảng trắng có thể khác bản CSV trung gian cũ; đã đối chiếu ID và các trường nội dung sau chuẩn hóa khoảng trắng. Không coi đây là thay đổi nhãn hay một lần lấy mẫu mới.

## Thu thập thủ công bằng web hiện có

1. Chạy `scripts/serve_annotation.py`, mở `http://127.0.0.1:8765`, chọn người gán nhãn trên thanh công cụ. SQLite giữ review, nhãn và lịch sử, không xóa để dọn dataset.
2. Chọn sản phẩm đã có hoặc nhập tên + link Shopee cho sản phẩm mới; web tự cấp mã sản phẩm/shop nội bộ. Nhập nguyên văn review, số sao và thời gian đăng thực tế. Ngày thu thập là trường riêng, không thay thế ngày đăng; không đoán trường thiếu.
3. Chọn file ảnh review và ảnh sản phẩm đúng biến thể. Web lưu ảnh vào `customer_img/`, `product_img/`, ghi đường dẫn. Duy trì cùng ID khi sửa một review.
4. Người A gán nhãn và lý do; người B đối chiếu bằng chứng, xác thực/phân xử. Rà soát nhóm chỉ cung cấp bằng chứng, không tự đổi nhãn từng review. Web chưa hỗ trợ đầy đủ gán nhãn mù độc lập; cần bổ sung trước khi đo đồng thuận chính thức.
5. Thu theo nhiều review cùng sản phẩm, ghi cách chọn mẫu và khoảng thời gian quan sát. Có thể bắt đầu 20–30 sản phẩm, khoảng 15–20 review mỗi sản phẩm để đạt 300–500. Không chỉ chọn các review đáng ngờ; mẫu này không đại diện tỷ lệ spam của toàn sàn.

## Quan hệ giữa CSV và database

SQLite là nơi web làm việc; CSV là bản xuất phục vụ xử lý. Nút **Xuất CSV cho Excel** hợp nhất review trong web với `data/raw/self_collected_merged.csv` theo ID, giữ các review cũ ngoài web. Nút **Xuất Excel (.xlsx)** tải trực tiếp workbook Unicode cùng dữ liệu hợp nhất, không ghi đè CSV. Cả hai định dạng giữ mỗi review một dòng với nhãn của hai người và nhãn cuối riêng.

CSV cũ chưa tự nhập ngược vào web. Với review đã có trên web, bản xuất lấy nhãn hiện tại trong database; không sửa song song CSV và web. Chưa tự phát hiện một review thực tế bị nhập dưới hai ID khác nhau.

Đọc [hướng dẫn mã tự động, CSV hai người và chuyển dữ liệu cũ](WEB_COLLECTION_CSV.md). Hai nội dung mất dấu vẫn cần đối chiếu nguồn; đổi encoding không thể tái tạo ký tự đã mất.

## Lệnh kiểm tra và tái tạo khi cần

```powershell
.\.venv\Scripts\python.exe scripts/import_annotations.py data/raw/self_collected_merged.csv --output-dir data/interim/self-check
.\.venv\Scripts\python.exe scripts/import_annotations.py data/raw/ViMRHP.xlsx --sheet reviews --output-dir data/interim/vimrhp-check
.\.venv\Scripts\python.exe scripts/prepare_research_pool.py --run-dir data/interim/public-pool
.\.venv\Scripts\python.exe -m pytest -q
```

Đọc `quality_report.json`: schema hợp lệ chưa đồng nghĩa đã có nhãn chuẩn hoặc nội dung đã xác minh. Các thư mục đầu ra được tạo khi cần; có thể bỏ sau đối chiếu, không xóa SQLite hay dữ liệu gốc.

Tiếp theo: phục hồi nội dung → pilot gán nhãn → xử lý bất đồng/khóa guideline → gán nhãn chính thức → chống trùng/rò rỉ → chia tập. Giữ nguồn tự thu thập tách riêng. Nếu dùng để chọn mô hình/ngưỡng thì đó là dev, không dùng lại làm test độc lập. Xem `EXPERIMENT_PLAN.md`.
