# Web gán nhãn chung và rà soát nhóm

## Khởi động bằng PowerShell

Chạy tại thư mục gốc dự án:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe scripts/serve_annotation.py --setup-window
.\.venv\Scripts\python.exe scripts/serve_annotation.py
```

`--setup-window` mở cửa sổ tạo tài khoản trên máy đang chạy lệnh: nhập hai tên khác nhau (2–40 chữ Latin, số, `_`, `-`), mật khẩu từ 12 ký tự và nhập lại. Ô mật khẩu có dấu `*` và tùy chọn hiện/ẩn. Nhấn nút tạo hai tài khoản để lưu. Chỉ dùng lần đầu; đóng cửa sổ mà chưa lưu thì không tạo tài khoản nào. Nếu muốn dùng terminal, `--setup` vẫn được hỗ trợ, có dấu `*` trên Windows và cho nhập lại khi sai. Không có mật khẩu mặc định. Cả hai tài khoản được quyền phân xử chéo/quyết định nhóm; người thu thập không tự chốt review của mình. Đây là thiết kế cho nhóm nghiên cứu hai người, chưa có vai trò quản trị thứ ba riêng.

Mở http://127.0.0.1:8765. Dùng hai hồ sơ trình duyệt hoặc Edge thường + cửa sổ InPrivate để đăng nhập A và B cùng lúc. Hai tab cùng hồ sơ dùng chung phiên đăng nhập. Giữ terminal chạy; Ctrl+C để dừng. Các file `.html` trong dự án chỉ là trang chuyển tới đăng nhập; không còn bản gán nhãn chạy offline. Mở file trực tiếp sẽ chuyển về máy chủ mặc định 127.0.0.1:8765. Với cổng khác/máy khác, mở URL máy chủ tương ứng.

## Không nhập được mật khẩu / quên mật khẩu

Bản trước dùng `getpass`: khi nhập không hiện ký tự hoặc dấu sao, nhưng vẫn nhận phím. Bản mới có cửa sổ để tránh nhầm lẫn này. Chạy lệnh trực tiếp trong PowerShell/Terminal của VS Code, không dùng bảng Output của Code Runner. Không truyền mật khẩu trong câu lệnh, ảnh chụp hoặc chat.

Nếu báo đã có tài khoản, không xóa database. Đặt lại mật khẩu của tài khoản đã tạo:

```powershell
.\.venv\Scripts\python.exe scripts/serve_annotation.py --reset-password TEN_TAI_KHOAN --password-window
```

Thay `TEN_TAI_KHOAN` bằng tên thật. Lệnh chỉ dành cho người vận hành có quyền truy cập máy chủ/database. Mật khẩu mới được băm; mọi phiên của tài khoản đó hết hiệu lực, review và nhãn không thay đổi. Nếu dùng database khác, thêm cùng `--db` như khi khởi động server. Không chạy `--setup-window` để ghi đè tài khoản đã có.

**Sau khi cập nhật code:** tại terminal đang chạy server, bấm Ctrl+C, chạy lại `scripts/serve_annotation.py`, rồi tải lại trang. Server đang chạy không tự nạp code mới.

## Phạm vi bảo vệ đăng nhập

Máy chủ chỉ cung cấp `/login` và API đăng nhập cho khách chưa xác thực. Truy cập `/` hoặc đường dẫn HTML khi chưa đăng nhập được chuyển đến `/login`; API review, lịch sử, nhóm, xuất CSV và ảnh yêu cầu phiên còn hiệu lực. Template ứng dụng không được phục vụ như tệp tĩnh. Đăng xuất/hết phiên bị chặn ở máy chủ; giao diện kiểm tra lại phiên khi trở về tab và mỗi 30 giây. Không dùng VS Code Live Server hoặc `python -m http.server` để thay thế server này.

Ba file HTML trong `app/collection/` chỉ còn trang chuyển tới đăng nhập, không chứa công cụ offline. Mã offline cũ được lưu dưới dạng `.html.txt` trong `archive/` để tham khảo; server không phục vụ các bản này. Bản HTML đã sao chép ra ngoài dự án trước đây không tự cập nhật.

Đăng nhập bảo vệ truy cập qua web, không mã hóa ổ đĩa và không ngăn người có quyền filesystem đọc CSV/ảnh/database hay sửa mã nguồn. Để bảo vệ trên máy dùng chung, giới hạn quyền Windows đối với thư mục dự án và các bản xuất. Không chia sẻ nguyên thư mục/database cho người chỉ được phép dùng web.

## Luồng sử dụng

1. A đăng nhập, tạo review: mã sàn/shop/sản phẩm, nội dung nguyên văn, sao, giờ đăng nếu nguồn có. Chọn ảnh từ máy; máy chủ tự lưu ảnh vào `customer_img/` hoặc `product_img/` và gắn đường dẫn vào review khi lưu. Chọn một nhãn chính; suspicious cần nhãn phụ; độ tự tin tùy chọn trong [0, 1].
2. B đăng nhập, bấm **Tải lại danh sách**, mở review của A. Hai người đều xem được dữ liệu nguồn và ảnh. B không sửa nguồn của A; B ghi nhận nhãn của mình, xem nhận định của A và ghi bằng chứng.
3. B có thể **Lưu nhận định** trước, hoặc đánh dấu đã đối chiếu nguồn + ghi lý do rồi **Chốt nhãn cuối**. Nhãn A và B vẫn được lưu riêng. `uncertain` đã phân xử vẫn không phải nhãn thật/giả dùng để huấn luyện nhị phân.
4. Sau khi chốt, review bị khóa. **Mở lại để phân xử** yêu cầu lý do; quyết định cũ còn trong lịch sử. Nếu A sửa dữ liệu nguồn sau khi mở lại, các nhận định hiện hành bị xóa để gán lại trên nguồn mới; lịch sử vẫn giữ đầy đủ bản cũ. Không tự chuyển nhãn cũ sang nội dung đã đổi.
5. **Xem lịch sử** hiển thị ai, khi nào, thao tác và bản dữ liệu tại thời điểm đó. Nếu hai người lưu đồng thời, bản lưu sau bị từ chối do phiên bản đã đổi: tải danh sách và mở lại review để đối chiếu trước khi thử lại.
6. **Xuất CSV** ghi tệp mới `data/raw/shared_annotations_<mã>.csv`, đồng thời tải một bản về trình duyệt. Mỗi review có một dòng cho mỗi người đã gán nhãn. Bốn cột phân xử chỉ xuất trên dòng đầu của review để importer không đọc trùng quyết định. Đường dẫn ảnh tương đối theo vị trí `data/raw`; dùng bản trong dự án khi chạy importer.

Dữ liệu và mật khẩu băm nằm trong `data/interim/annotation_shared.sqlite3`. Không lưu mật khẩu thô trong HTML/CSV. Lịch sử được ghi nối tiếp bằng API, không có nút xóa lịch sử; người có quyền sửa trực tiếp database trên máy vẫn có thể thay đổi nó. Ảnh chọn nhưng chưa lưu review có thể nằm trong thư mục mà chưa được liên kết; không tự xóa chúng. SQLite và ảnh phải được sao lưu cùng nhau (dừng server trước khi sao chép). Dữ liệu CSV cũ chưa tự nhập vào database này; không có đồng bộ Google Sheets hoặc huấn luyện tự động.

## Rà soát group spam

Mở tab **Rà soát group spam** → **Chạy rà soát**. Phạm vi nhóm là `(sàn, shop, sản phẩm)`, không gom nhầm hai shop bán cùng loại hàng.

- Văn bản: chuẩn hóa Unicode NFC, chữ thường, khoảng trắng; so từng cặp bằng `SequenceMatcher`. Ngưỡng thử nghiệm 0,85; nội dung ngắn dưới 20 ký tự chỉ xét trùng hoàn toàn. Hiển thị các cặp, điểm giống, thành viên và văn bản để người duyệt kiểm tra. Nhóm là thành phần liên thông: không bảo đảm mọi cặp đều giống nhau. Điểm giống không phải xác suất spam; chưa phát hiện ngữ nghĩa/paraphrase.
- Thời gian: ít nhất 3 review, ít nhất 70% số review đã thu thập của sản phẩm trong cửa sổ mặc định 24 giờ. Hiển thị giờ bắt đầu, số review/tổng mẫu, phân bố sao và số thiếu giờ đăng. Chỉ là tập trung thời gian trong mẫu, chưa có tần suất nền của sàn; khuyến mãi hoặc cách lấy mẫu có thể tạo cảnh báo tương tự. Chỉ hiển thị cửa sổ đầu tiên đạt điều kiện của mỗi sản phẩm.
- Không tự điền giờ đăng bằng giờ thu thập. Không biết giờ: để trống, ghi ngày nguồn trong ghi chú. Bản ghi không có múi giờ/giờ đăng không dùng để suy ra cụm thời gian.
- Quản trị viên chọn **Có dấu hiệu nghi vấn / Bác bỏ cảnh báo / Chưa đủ bằng chứng**, ghi lý do và lưu. Quyết định này ở cấp nhóm, không sửa bất kỳ nhãn riêng lẻ nào. Các cặp trùng có thể là nhập trùng nguồn, không mặc định là spam có tổ chức.
- Kết quả gắn với phiên bản dữ liệu. Khi dữ liệu/nhận định thay đổi, cần chạy lại trước khi quyết định nhóm; lịch sử quyết định cũ vẫn giữ trong database. Giao diện mở lại lần gần nhất, API trả 10 lần gần nhất.

Đây là công cụ sàng lọc tập nhỏ: so gần giống tối đa 300 review đầu mỗi sản phẩm, tối đa 5.000 ký tự/review và luôn có thông tin giới hạn. Chưa dùng cho benchmark hoặc kết luận khoa học. Hiệu chuẩn ngưỡng trên tập validation đã được người gán nhãn ở cấp nhóm; đánh giá precision/recall trên tập test riêng. Chốt tiêu chí bằng chứng trước khi dùng nhóm làm nhãn chuẩn. Vì người B thấy nhãn A, bước này là phân xử có tham khảo, không phải thí nghiệm gán nhãn độc lập để báo cáo Cohen’s kappa.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_shared_annotation.py tests/test_smoke.py -q
.\.venv\Scripts\python.exe scripts/import_annotations.py data/raw/shared_annotations_<mã>.csv --output-dir data/interim/shared-check
```

Thay `<mã>` bằng tên tệp xuất thật. Kiểm tra `quality_report.json`; `reviews.jsonl`, `annotations.jsonl`, `adjudications.jsonl` là ba đầu ra schema. Không sửa CSV để biến thiếu dữ liệu thành bằng chứng.

Test tự động dùng database tạm, không ghi vào dữ liệu thật: quyền truy cập, phân xử chéo, giới hạn độ tự tin, xung đột phiên bản, ảnh upload, CSRF, lịch sử, gần giống, phân biệt shop, cảnh báo thời gian, quyết định nhóm giữ nguyên nhãn và CSV đi qua importer.

Test thủ công: A tạo ba review thử cùng sản phẩm với nội dung giống và giờ đăng cách nhau một giờ; B mở và phân xử một review; chạy rà soát và lưu quyết định nhóm; xác nhận nhãn từng review không đổi. Dùng database thử riêng để không lẫn dữ liệu tổng hợp vào dataset:

```powershell
.\.venv\Scripts\python.exe scripts/serve_annotation.py --db data/interim/annotation_trial.sqlite3 --setup-window
.\.venv\Scripts\python.exe scripts/serve_annotation.py --db data/interim/annotation_trial.sqlite3 --port 8766
```

Ảnh và CSV xuất vẫn lưu trong các thư mục dự án; không dùng dữ liệu thử làm dữ liệu nghiên cứu.

## Hai máy khác nhau

Chỉ một máy chạy server/database. Trong mạng nội bộ tin cậy, chạy với `--host 0.0.0.0`; máy B mở `http://<IP-máy-chủ>:8765`. Nếu Windows Firewall hỏi, chỉ mở cho mạng riêng phù hợp. Không chạy hai bản server/database riêng rồi mong chúng tự đồng bộ. Server này là bản nghiên cứu chạy nội bộ bằng HTTP, không đưa trực tiếp lên Internet; triển khai từ xa cần HTTPS và cấu hình triển khai chuyên biệt. Nút tải lại danh sách là đồng bộ thủ công, không cập nhật realtime để tránh ghi đè nội dung đang nhập.
