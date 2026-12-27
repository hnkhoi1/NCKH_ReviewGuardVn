# Giao diện trực tiếp — 26/12/2026

Chạy tại thư mục gốc dự án:

```powershell
.\.venv\Scripts\python.exe scripts/serve_annotation.py
```

Mở http://127.0.0.1:8765. Không cần tạo tài khoản hay nhập mật khẩu. Chọn người gán nhãn trên thanh công cụ: dùng lại tên tài khoản cũ nếu có, hoặc `nguoi_1` / `nguoi_2` cho dữ liệu mới. Mỗi tab giữ lựa chọn riêng; đây là tên ghi nhận thao tác, không phải xác thực danh tính. Lưu dữ liệu trước khi đổi người.

- Giữ nhập review, tải ảnh, nhãn chính/phụ, độ tự tin và lịch sử.
- Không nhập lý do/bằng chứng khi lưu, chốt, mở lại hoặc quyết định nhóm. Ghi chú cũ vẫn được giữ và xuất.
- Chốt nhãn cuối bằng người còn lại, sau khi tích xác nhận đã đối chiếu nguồn.
- Chỉ có nút **Xuất Excel (.xlsx)**; Unicode, đủ nhãn hai người và nhãn cuối. Dữ liệu làm việc vẫn lưu trong SQLite. CSV cũ được đọc để giữ review chưa có trên web; không bị ghi đè khi xuất Excel.
- Bằng chứng do bộ rà soát nhóm tạo ra vẫn hiển thị để hỗ trợ quyết định.

Ứng dụng chỉ chạy trên localhost. Đã bỏ hoàn toàn chức năng đăng nhập, tạo tài khoản và đặt lại mật khẩu. Dừng server cũ bằng Ctrl+C, chạy lại lệnh và Ctrl+F5 để cập nhật giao diện.

## Lưu dữ liệu và nhãn

Web dùng `data/interim/annotation_shared.sqlite3`. Khi mở database cũ, server chuyển tên người dùng sang danh sách người gán nhãn, giữ nguyên review, nhãn và lịch sử. Những bảng xác thực cũ nếu còn trong database không được dùng để xác thực; database mới không tạo các bảng đó. Không xóa database để cập nhật giao diện.

Người thu thập lưu dữ liệu nguồn và nhãn của mình. Người còn lại có thể gán nhãn riêng và chốt nhãn cuối. Chọn đúng người trước khi thao tác; không có xác thực danh tính. Giới hạn hai bộ nhãn khi xuất Excel vẫn được giữ.

Ảnh mới được lưu trong `cus_img/` và `product_img/` sau khi lưu review. Ảnh sản phẩm bắt buộc, ảnh review tùy chọn. Tên đúng cấu trúc `cus-<số review>-<số sản phẩm>` và `product-<số sản phẩm>`; nhiều ảnh dùng thư mục con. Xem [quy tắc ảnh](../../docs/IMAGE_COLLECTION.md). Excel lưu đường dẫn ảnh, không nhúng ảnh. Rà soát nhóm chỉ đề xuất dấu hiệu để người gán nhãn quyết định, không tự đổi nhãn review.

## Kiểm tra

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_shared_annotation.py
```

Có thể thử trên database riêng bằng `--db data/interim/annotation_trial.sqlite3 --port 8766`. Không chạy VS Code Live Server để thay thế server Python.

## Xóa review

Mở review, bấm **Xóa review** và xác nhận. Thao tác xóa mềm: review không còn trong kho, rà soát nhóm hoặc bản xuất mới, kể cả khi CSV cũ còn bản ghi đó. Lịch sử, nhãn và ảnh vẫn được giữ trong máy; số review đã cấp không được dùng lại. File Excel đã tải trước đó không tự thay đổi. Cả hai người được chọn đều có thể xóa vì ứng dụng không xác thực danh tính. Chưa có nút khôi phục trên giao diện.
