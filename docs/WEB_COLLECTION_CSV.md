> **Cập nhật giao diện 26/12/2026:** web mở trực tiếp, chọn người gán nhãn không cần mật khẩu. Chỉ giữ nút **Xuất Excel (.xlsx)**, đã bỏ nút CSV và ô nhập lý do/bằng chứng. Những mô tả CSV bên dưới dành cho định dạng/luồng tương thích cũ. File CSV và ghi chú cũ không bị xóa.

# Web thu thập và xuất Excel / CSV

Web có nút **Xuất Excel (.xlsx)** và **Xuất CSV cho Excel**. XLSX dùng Unicode và font Calibri, không cần chọn encoding khi mở. Với CSV, nếu Excel nhận sai encoding, dùng **Data → From Text/CSV → UTF-8 (65001)** và đặt các cột mã là Text. Không lưu lại bằng CSV ANSI.

## Nhập và gán mã

1. Chọn sản phẩm đã có, hoặc chọn **Sản phẩm mới**, nhập tên và link Shopee đầy đủ.
2. Nhập nguyên văn review, số sao, thời gian đăng; chọn file ảnh review và ảnh sản phẩm.
3. Chọn nhãn và lưu. Máy chủ tự cấp mã sản phẩm/shop dạng số 10 chữ số, kiểm tra không trùng trong mỗi danh mục. Mã là định danh nội bộ, không phải mã thật trên sàn.
4. Link Shopee dạng `/product/shop/product` và `-i.shop.product` được quy về cùng nguồn. Các review cùng sản phẩm dùng chung mã; sản phẩm khác có mã khác; cùng shop dùng chung mã shop. Tên giống nhau không đủ để kết luận cùng sản phẩm. Hiện chỉ tự nhận diện link Shopee đầy đủ, chưa hỗ trợ link rút gọn hoặc sàn khác cho sản phẩm mới.
5. Khi sửa nội dung/nhãn, mã sản phẩm không đổi. Mã nguồn được truy vết qua `Link sản phẩm nguồn`; không dùng mã ngẫu nhiên để ghép trực tiếp với mã sản phẩm gốc của ViMRHP.

## Nhãn của hai người

Cả XLSX và CSV xuất một dòng/review. `Nhãn chính`, `Nhãn phụ`, `Mã người gán nhãn` thuộc người thu thập khi đã có annotation. Người còn lại có các cột riêng:

- `Mã người gán nhãn thứ hai`
- `Nhãn chính người thứ hai`
- `Nhãn phụ người thứ hai`
- `Độ tự tin người thứ hai (0–1)`
- `Ghi chú người thứ hai`
- `Phiên bản hướng dẫn người thứ hai`

Chưa được người thứ hai gán thì để trống; không sao chép nhãn người đầu sang. Nhãn phân xử nằm trong bốn cột riêng, không thay thế hai nhận định. Importer đọc cả dạng một dòng/hai người và dạng cũ nhiều dòng/review.

## Xuất dữ liệu

Bấm **Xuất Excel (.xlsx)** để tải `self_collected_dataset.xlsx` về thư mục tải xuống của trình duyệt. Sheet `reviews` giữ đủ 45 cột (gồm số thứ tự review và sản phẩm), gồm hai bộ nhãn và nhãn phân xử. Mã được lưu kiểu Text; số sao và độ tự tin là số; văn bản có dấu, xuống dòng và emoji được giữ (chuẩn hóa kiểu xuống dòng sang LF). Có bộ lọc, cố định hàng tiêu đề và màu phân biệt nhóm nhãn. Nhãn chưa có để trống. Nội dung bắt đầu bằng `=` vẫn được lưu là văn bản, không chạy thành công thức.

XLSX lấy dữ liệu mới nhất từ web và giữ review chỉ có trong CSV chuẩn, giống quy tắc hợp nhất của CSV. Nút này chỉ tải bản Excel, không ghi đè CSV hoặc tạo thêm dataset trong `data/raw`. Lịch sử ghi nhận lần xuất. Đường dẫn ảnh là tham chiếu, không nhúng ảnh; để kiểm tra ảnh khi nhập lại, đặt workbook trong `data/raw` hoặc điều chỉnh đường dẫn theo vị trí workbook.

Nếu có ô vượt giới hạn 32.767 đơn vị UTF-16 hoặc ký tự điều khiển Excel không hỗ trợ, web báo lỗi thay vì cắt mất nội dung. Xuất XLSX thực hiện trực tiếp trên web localhost, không cần đăng nhập.

Bấm **Xuất CSV cho Excel** để cập nhật `data/raw/self_collected_merged.csv` và tải một bản về máy. Các review chỉ có trong CSV cũ được giữ lại; các review cùng `review_id` với database lấy trạng thái hiện tại từ web. Bản trước xuất được ghi trong lịch sử SQLite. Không sửa song song nhãn trong CSV và web: với review đã có trong web, database là bản làm việc chính.

Việc xuất chưa tự phát hiện hai ID khác nhau nhưng cùng một review thực tế; cần rà soát trước thực nghiệm. Không gộp chỉ vì nội dung giống nhau. CSV cũ cũng chưa tự nhập ngược vào web.

Đóng CSV trong Excel trước khi xuất vì Windows có thể chặn thay thế file. Nếu bị chặn, bản cũ được giữ; web báo lỗi để thử lại.

## Chuyển dữ liệu cũ và kiểm tra

Đã chuyển thành công dữ liệu hiện có ngày 24/12/2026: CSV có 3 review, 2 annotation cũ, 2 mã sản phẩm nội bộ và các cột người thứ hai còn trống vì chưa có nhận định tương ứng. Sáu đường dẫn ảnh đọc được; importer không báo lỗi. Database có một review riêng từ web; review này được hợp nhất vào CSV khi bấm Xuất CSV cho Excel. Chỉ cần khởi động lại server để dùng giao diện mới.

Dừng server cũ, đóng CSV rồi chạy trong thư mục dự án:

```powershell
.\.venv\Scripts\python.exe scripts/migrate_collection_format.py
.\.venv\Scripts\python.exe scripts/serve_annotation.py
```

Migration đổi mã qua danh mục dùng chung, thêm cột nhãn thứ hai, giữ văn bản và nhãn cũ. Lịch sử lưu dữ liệu trước đổi. Chạy lại không đổi mã đã chuyển. Không xóa SQLite để làm mới app.

```powershell
.\.venv\Scripts\python.exe scripts/import_annotations.py data/raw/self_collected_merged.csv --output-dir data/interim/self-check
.\.venv\Scripts\python.exe -m pytest -q
```

Hai review cũ đã mất dấu thành `?` không thể khôi phục chính xác chỉ bằng đổi font/encoding. Giữ nguyên và đối chiếu lại nguồn; không đoán câu rồi xem đó là dữ liệu gốc. UTF-8 ngăn lỗi khi lưu mới, không tái tạo ký tự đã mất.
