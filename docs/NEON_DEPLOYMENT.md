# Neon + Render: triển khai ReviewGuard VN

## 1. SQL trong Neon

Tạo project Singapore, bật Postgres và Object Storage. Mở SQL Editor, chọn đúng database/branch, copy toàn bộ `sql/neon_schema.sql` rồi Run. Có thể chạy lại: không xóa bảng/dữ liệu cũ. Không chạy SQL này để chuyển đổi trực tiếp một schema khác có bảng cùng tên nhưng cấu trúc khác.

SQL lưu review, hai annotation và nhãn cuối trong JSON được kiểm tra; lịch sử, xóa mềm, catalog, bộ đếm và liên kết ảnh có bảng riêng. View `review_image_links` liệt kê đường dẫn/object key của ảnh. `active_reviews` loại review đã xóa mềm. SQL không tạo bucket và không tự upload file, cũng không tự tính điểm ảnh: chống trùng 90% được thực thi ở backend trước khi ghi liên kết ảnh.

Tạo bucket private `reviewguard-images`. Lấy connection string Postgres và endpoint/credential storage từ Neon. Không đưa secret vào SQL, Git hoặc chat. Cấp credential storage có quyền đọc/ghi. Giữ SSL trong connection string do Neon cung cấp.

## 2. Cấu hình Render

Kết nối repo, nhánh `feature/week1-huy`, chọn Web Service Python. Có thể dùng `render.yaml` làm Blueprint hoặc cấu hình thủ công:

- Build: `pip install -r requirements.txt && pip install -e .`
- Start: `python scripts/serve_annotation.py`
- Health check: `/health`
- Region: Singapore.

Thiết lập biến môi trường theo `.env.example`. `DATABASE_URL` là chuỗi Postgres; `STORAGE_ENDPOINT_URL`, `STORAGE_ACCESS_KEY_ID`, `STORAGE_SECRET_ACCESS_KEY`, `STORAGE_BUCKET`, `STORAGE_REGION` lấy từ cấu hình storage Neon. Không tự đoán endpoint/region. `DATA_ROOT=/tmp/reviewguard` chỉ là cache, mất cache không mất ảnh trong bucket. `APP_BASE_URL` là URL HTTPS Render (không có dấu / cuối). Render tự cung cấp `PORT`.

Public web yêu cầu `APP_ACCESS_USER` và `APP_ACCESS_PASSWORD`: trình duyệt hiện hộp nhập thông tin truy cập dùng chung cho hai người. Đây là khóa truy cập nhóm, không xác minh độc lập tên người gán nhãn. Không bật lại giao diện login cũ. Khi chỉ chạy localhost và không đặt các biến cloud, app vẫn dùng SQLite/folder như trước. App không tự đọc file .env; đặt biến trong Render Environment hoặc shell.

Bật auto-deploy nếu muốn. Review/ảnh/nhãn thay đổi trực tiếp trên web, không cần push; đổi code vẫn cần deploy. Mỗi request mở kết nối PostgreSQL, dùng khóa giao dịch chung cho thao tác ghi để giữ việc cấp số và chống trùng nhất quán. Thiết kế này phù hợp nhóm nhỏ, chưa tối ưu cho tải lớn. PostgreSQL sequence có thể có khoảng trống sau giao dịch thất bại; không dùng lại số review đã cấp.

## 3. Chuyển dữ liệu cũ (tùy chọn)

Chạy SQL trước; chưa khởi động web cloud nếu muốn nhập toàn bộ SQLite vào đích rỗng. Dừng web local trong lúc chuyển. Cài requirements, thiết lập biến môi trường Neon/storage trên máy rồi chạy:

```powershell
.\.venv\Scripts\python.exe scripts/migrate_to_neon.py --source-db data/interim/annotation_shared.sqlite3 --source-root .
```

Lệnh trên chỉ kiểm kê. Nếu file ảnh đều có và số liệu đúng, thêm `--apply` để chuyển. Script chỉ chấp nhận các bảng đích rỗng; không ghi đè review có sẵn. Giữ ID, số thứ tự, annotation, lịch sử và tombstone xóa mềm. Nếu object key đã có nội dung khác, dừng. DB commit theo giao dịch; nếu lỗi sau khi upload, một số object có thể đã tồn tại, chạy lại sẽ kiểm tra trước khi dùng lại. Bản local không bị xóa.

Chỉ chuyển dữ liệu từ SQLite và ảnh liên kết; các review chỉ có trong CSV/XLSX chưa nhập vào web không tự được nhập. Không chuyển mật khẩu/phiên đăng nhập cũ. Không lưu Excel xuất vào Git.

## 4. Kiểm tra trên cloud

- Tạo review không có ảnh khách nhưng có ảnh sản phẩm; thử thiếu ảnh sản phẩm phải bị chặn.
- Người thứ hai đối chiếu và chốt; kiểm tra Excel có đủ hai bộ nhãn.
- Upload lại cùng ảnh sản phẩm: dùng lại đường dẫn nếu >=90%.
- Redeploy/restart: mở lại ảnh và review, kiểm tra bộ đếm tiếp tục.
- Xóa mềm: không còn trong bản xuất mới, lịch sử vẫn còn.
- Bỏ xác thực truy cập: API/ảnh phải yêu cầu khóa nhóm.

SQL và Object Storage là hai hệ thống riêng: không có giao dịch phân tán. Backend upload trước commit DB, cố gắng dọn object khi rollback. Khi process bị dừng đột ngột có thể còn object chưa liên kết; không tự xóa hàng loạt để tránh mất dữ liệu. Sao lưu database và bucket trước thay đổi lớn.

Kiểm thử local: `python -m pytest -q`. Test tự loại biến cloud để không ghi vào database/bucket thật. Các test PostgreSQL boundary và storage dùng giả lập; vẫn phải hoàn tất kiểm tra kết nối trên tài khoản Neon của bạn trước khi sử dụng chính thức.
