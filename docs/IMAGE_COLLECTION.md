# Lưu và đối chiếu ảnh — 27/12/2026

## Quy tắc mã

Review mới dùng mã `cus-<số review>-<số sản phẩm>`. Số review tăng trên toàn bộ dữ liệu web khi lưu thành công, kể cả review không có ảnh. Số sản phẩm được cấp theo sản phẩm, không theo số ảnh; cùng sản phẩm dùng lại cùng số. Excel có hai cột Số thứ tự review và Số thứ tự sản phẩm để đối chiếu với mã sản phẩm nội bộ hiện có. Không đổi mã shop/sản phẩm nội bộ cũ hoặc đổi tên ảnh cũ.

Ví dụ: `cus-1-1`, `cus-2-1`, `cus-3-2` (không có ảnh), `cus-4-2`. Khi đó không có file ảnh `cus-3-2`, ảnh review thứ tư vẫn là `cus-4-2.png`. Mỗi lần sửa/gán nhãn lại không cấp số mới. Khởi động lại không làm bộ đếm quay về 1. SQLite cấp số trong giao dịch, tránh trùng khi hai người lưu cùng lúc.

Ảnh đầu tiên: `cus_img/cus-4-2.png`, `product_img/product-2.png`. Nếu nhiều ảnh, giữ nguyên tên và chuyển sang thư mục con: `cus_img/2/cus-4-2.png`, `product_img/2/product-2.png`, v.v. Không thêm phần thứ tư vào tên review và không ghi đè ảnh đã có. Đuôi file theo định dạng ảnh thật (jpg/png/webp/gif).

Dữ liệu web cũ được cấp số tương ứng khi khởi động để tiếp tục bộ đếm, giữ nguyên ID, ảnh, nhãn và lịch sử cũ. `customer_img/` vẫn được đọc để tương thích; ảnh review mới lưu ở `cus_img/`. Các dataset công khai/CSV chưa nhập vào web không nằm trong bộ đếm này.

## Thao tác web

1. Chọn sản phẩm có sẵn hoặc nhập tên/link sản phẩm mới.
2. Tải ảnh sản phẩm (bắt buộc). Nếu sản phẩm đã có ảnh, web điền lại ảnh có sẵn; không phải tải lại mỗi review. Chọn đúng ảnh/biến thể tham chiếu khi thu thập.
3. Ảnh review là tùy chọn. Nhập nội dung, số sao, nhãn rồi lưu.
4. Upload được lưu tạm tại `data/interim/image_uploads/`, chỉ được đặt tên chính thức khi lưu review thành công. File tạm đã dùng được dọn sau khi lưu; ảnh của bản nháp bỏ dở có thể còn ở thư mục tạm.
5. Sau khi lưu, web hiển thị điểm so sánh; xuất Excel giữ đường dẫn ảnh, điểm, hai bộ nhãn và nhãn cuối. Không nhúng ảnh vào Excel.

Không có ảnh sản phẩm đọc được thì server từ chối lưu. Không có ảnh review vẫn lưu bình thường, trạng thái `no_review_image`, không đặt điểm bằng 0 và không suy luận là review đáng ngờ. Server chỉ chấp nhận ảnh tải lên cho đúng người/bản nháp hoặc ảnh đã liên kết với review/sản phẩm đang chọn.

## So sánh ảnh

`src/reviewguard/image_compare.py` là triển khai chính, `img_processed/image_compare.py` giữ import tương thích. Web tự so sánh các ảnh review với các ảnh sản phẩm liên kết trong bản ghi, không quét ghép toàn bộ hai folder. Điểm cao nhất và cặp ảnh tương ứng được lưu.

Mặc định dùng average hash 64 bit (`ahash64`, chỉ cần Pillow). Đây là baseline đo độ giống bố cục sáng/tối; nhạy với góc chụp, nền, không phân biệt màu tốt và không xác minh được hàng thật/giả hoặc đúng biến thể. Điểm 1 không chứng minh review thật. Chưa hiệu chuẩn ngưỡng: giữ `uncertain`, không tự đổi nhãn. Bộ mã hóa MobileCLIP tùy chọn vẫn được giữ cho thực nghiệm sau, không tự tải mô hình.

Muốn chạy lại trên file xuất: đặt `self_collected_dataset.xlsx` vào `data/raw` để các đường dẫn tương đối đúng, rồi chạy:

```powershell
.\.venv\Scripts\python.exe scripts/compare_review_images.py data/raw/self_collected_dataset.xlsx --output data/processed/image_comparison.xlsx
```

Hỗ trợ CSV hoặc XLSX. File đầu ra riêng, giữ các nhãn, điều chỉnh đường dẫn ảnh theo vị trí file đầu ra. Không sửa file nguồn.

Kiểm thử:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_shared_annotation.py tests/test_image_processing.py
```

## Chống lưu ảnh sản phẩm trùng

Khi lưu review, backend so ảnh shop mới với gallery của đúng sản phẩm. Nếu điểm >= 0.90, dùng lại đường dẫn ảnh cũ, không tạo file chính thức mới; file upload tạm được dọn sau commit. Nếu dưới ngưỡng thì lưu như bình thường. Áp dụng cả khi hai người lưu đồng thời. Không khử trùng ảnh review và không gộp ảnh giữa hai sản phẩm khác nhau. Các bản ảnh trùng đã có từ trước không tự bị xóa.

`image_dedup.py` đo màu RGB sau chỉnh EXIF và chuẩn hóa về 128×128, kết hợp tỷ lệ khung hình. 90% là ngưỡng kỹ thuật của phép đo này, không phải xác suất hai ảnh cùng sản phẩm; ảnh khác chi tiết nhỏ vẫn có thể đạt ngưỡng. Lịch sử `product_images_reused` giữ đường dẫn và điểm để kiểm tra. Đây là phép đo riêng với baseline so ảnh khách/shop.
