# REVIEWGUARD VN — HƯỚNG DẪN TAXONOMY V2

**Dự án:** ReviewGuard VN: Detecting Deceptive Reviews and Suspicious Review Patterns in Vietnamese E-Commerce
**Phiên bản:** Taxonomy v2.0
**Trạng thái:** Quy tắc nhãn và luồng xử lý đa phương thức; ngưỡng vận hành phải được hiệu chỉnh trên tập validation có nhãn và ghi lại phiên bản.
**Đối tượng:** Nhóm nghiên cứu và người gán nhãn

## 1. Mục đích và nguyên tắc

Tài liệu này hướng dẫn người gán nhãn đánh giá review bằng nội dung, bằng chứng hình ảnh và ngữ cảnh liên quan. Hệ thống có thể chấm điểm văn bản và hình ảnh đồng thời, nhưng **điểm máy là bằng chứng hỗ trợ, không phải nhãn chuẩn**. Nhãn chuẩn trong dataset vẫn do người gán nhãn xác nhận; trường hợp thiếu bằng chứng hoặc bất đồng đáng kể được giữ là `uncertain` hoặc đưa phân xử.

Các nguyên tắc bắt buộc:

1. Chạy nhánh văn bản và nhánh hình ảnh độc lập, có thể song song; chỉ kết hợp điểm sau khi hai nhánh hoàn tất hoặc xác định nhánh nào không có dữ liệu.
2. So ảnh review với ảnh tham chiếu của đúng sản phẩm và biến thể. Không xem ảnh cùng màu, cùng kiểu dáng hoặc ảnh gần giống là bằng chứng duy nhất của gian lận.
3. Điểm OCR là chất lượng nhận dạng chữ; điểm tương đồng ảnh là mức giống giữa hai ảnh. Hai điểm này không tự thân là xác suất review đáng ngờ.
4. Nếu có thể, người gán nhãn ghi nhãn ban đầu trước khi xem điểm mô hình để giảm thiên lệch neo (anchoring). Khi xem kết quả máy, người gán nhãn vẫn phải xác nhận hoặc bác bỏ bằng lý do cụ thể.
5. Không suy diễn một review là giả chỉ từ văn phong trôi chảy, chính tả tốt, số lượng từ khóa, ít chữ, điểm tương đồng ảnh hoặc việc nằm trong một cụm.

## 2. Nhãn cấp review

### 2.1 Nhãn chính

- **`trustworthy` — Có dấu hiệu phù hợp với trải nghiệm thật:** Nội dung mô tả trải nghiệm hoặc thông tin liên quan đến sản phẩm/dịch vụ và không có bằng chứng đáng tin cậy cho thấy review bị làm giả hoặc gây hiểu lầm. Nhãn này không có nghĩa là người gán nhãn đã xác minh danh tính hay giao dịch của người mua.
- **`suspicious` — Có bằng chứng đáng kể cần xếp vào nhóm đáng ngờ:** Có ít nhất một dấu hiệu cụ thể theo các nhãn phụ bên dưới. Chỉ dùng khi bằng chứng đủ rõ theo hướng dẫn; không dùng chỉ vì review ngắn, tích cực hoặc có ảnh giống ảnh shop.
- **`uncertain` — Chưa đủ bằng chứng:** Nội dung quá ngắn/mơ hồ, thiếu ngữ cảnh, ảnh không đọc được, không xác định được đúng sản phẩm/biến thể, hoặc người gán nhãn chưa thể phân loại nhất quán. Không đưa nhãn này vào huấn luyện nhị phân nếu chưa phân xử.

### 2.2 Nhãn phụ cho `suspicious`

Có thể chọn nhiều nhãn phụ khi bằng chứng hỗ trợ nhiều loại:

- **`deceptive_fake`:** Nội dung có bằng chứng cụ thể cho thấy trải nghiệm hoặc nhận định bị bịa đặt/đánh lạc hướng nhằm tác động người mua. Không gán chỉ từ giọng văn quảng cáo chung.
- **`spam_advertising`:** Quảng cáo, mã giới thiệu, lời kêu gọi sang nền tảng khác, thông tin tuyển dụng/vay vốn hoặc nội dung thương mại không thuộc review sản phẩm.
- **`off_topic`:** Nội dung chủ yếu không liên quan đến sản phẩm, dịch vụ hoặc giao dịch đang được đánh giá.
- **`misleading_manipulative`:** Có mâu thuẫn quan trọng giữa nội dung và thông tin review hiển thị, chẳng hạn đánh giá bằng chữ trái hẳn với số sao hoặc tuyên bố thuộc tính không khớp bằng chứng đã xác minh.
- **`media_product_mismatch`:** Ảnh review có bằng chứng rõ thuộc sản phẩm/biến thể khác với sản phẩm review; phải kiểm tra đúng biến thể, phụ kiện, ảnh crop và ảnh tham chiếu trước khi gán.
- **`ai_generated`:** Chỉ gán khi có căn cứ ngoài nhận định phong cách đơn thuần (ví dụ nguồn/provenance đáng tin cậy hoặc bằng chứng độc lập đã được quy trình nghiên cứu định nghĩa). Không gán chỉ vì văn bản mượt, đúng ngữ pháp hoặc có bố cục.
- **`poor_content`:** Review không cung cấp đủ thông tin để đánh giá nội dung, nhưng bản thân sự nghèo nàn không chứng minh review gian lận. Chỉ dùng như nhãn phụ nếu taxonomy/data contract cho phép; nếu không xác định được ý định thì dùng `uncertain`.

## 3. Quy trình chấm điểm hai nhánh

### 3.1 Đơn vị xử lý và ghép dữ liệu

Mỗi mẫu cần một `review_id` duy nhất. Gắn `product_id` và `variant_id` khi có; mọi ảnh gallery tham chiếu phải thuộc đúng sản phẩm/biến thể. Giữ văn bản OCR nguyên bản, văn bản đã người dùng xác nhận, đường dẫn ảnh, nguồn ảnh, phiên bản mô hình và trạng thái xử lý để có thể kiểm toán.

### 3.2 Nhánh nội dung review

Hàm chấm văn bản nhận văn bản đã xác nhận và trả về:

- `text_trust_score` trong `[0,1]`: mức độ nhánh nội dung ủng hộ nhận định review phù hợp với trải nghiệm đáng tin cậy; **điểm cao hơn nghĩa là nhánh nội dung có căn cứ hơn để xem là phù hợp/đáng tin cậy**. Điểm thấp không tự động chứng minh review giả.
- `text_model_version`, `text_score_status` và các bằng chứng giải thích phù hợp (ví dụ đoạn/cụm từ được mô hình chú ý), nếu có.

Nếu mô hình gốc cho xác suất lớp `suspicious`, chỉ được chuyển thành `text_trust_score = 1 - P(suspicious)` khi xác suất đã được hiệu chỉnh và định nghĩa lớp thống nhất. Nếu chỉ có logit/raw score chưa hiệu chỉnh, không gọi đó là xác suất hay độ tin cậy; phải hiệu chỉnh trên validation hoặc ghi rõ trạng thái raw. OCR confidence được lưu riêng, không nhập trực tiếp vào `text_trust_score`.

### 3.3 Nhánh hình ảnh

Hàm ảnh trả về bằng chứng riêng:

- `image_similarity_score`: độ tương đồng thô giữa ảnh review và ảnh gallery được chọn; lưu cặp ảnh tốt nhất, encoder/phương pháp, sản phẩm/biến thể tham chiếu và lỗi xử lý.
- `image_match_score` trong `[0,1]`: mức độ nhánh ảnh ủng hộ ảnh review tương thích với đúng sản phẩm/biến thể; **điểm cao hơn nghĩa là ảnh có vẻ tương thích hơn, điểm thấp hơn là ứng viên cần kiểm tra không khớp**. Chỉ dùng score đã hiệu chỉnh/định nghĩa trên dữ liệu phù hợp. Không đồng nhất score này với `image_similarity_score`: similarity thô thấp có thể do góc chụp, ánh sáng, crop hoặc biến thể.
- `image_score_status`: ví dụ `scored`, `no_review_image`, `no_seller_reference`, `uncertain`, `processing_error`.

Không có ảnh hoặc không có ảnh tham chiếu nghĩa là **thiếu modality**, không phải điểm rủi ro bằng 0 hay bằng 1. Trạng thái `compatible`/`mismatch_candidate` từ công cụ hiện tại là bằng chứng truy hồi sơ bộ, không phải xác nhận thật/giả.

### 3.4 Kết hợp điểm

Trong phiên bản v2, không cộng trực tiếp `text_trust_score` và `image_match_score` thành một số duy nhất. Hai score đo hai khía cạnh khác nhau và có thể mâu thuẫn; giữ chúng riêng và dùng quy tắc định tuyến ở Mục 4.2. Nếu nghiên cứu sau này bổ sung fusion score hoặc meta-classifier, đó là một thí nghiệm riêng: chỉ huấn luyện bằng dự đoán out-of-fold trên train, hiệu chỉnh/chọn ngưỡng trên validation có nhãn, khóa cấu hình trước test và không thay điểm thiếu bằng 0.

## 4. Chọn ngưỡng bằng Cohen's kappa và định tuyến review

### 4.1 Kappa không phải một giá trị ngưỡng có sẵn

Cohen's κ đo mức đồng thuận giữa hai bộ nhãn phân loại sau khi trừ phần đồng thuận kỳ vọng do ngẫu nhiên. Vì vậy không lấy một κ (ví dụ 0,7) làm ngưỡng score. Thay vào đó, thử nhiều ngưỡng `τ` trên score; tại mỗi `τ`, chuyển score thành nhãn nhị phân rồi tính Cohen's κ giữa dự đoán đó và nhãn tham chiếu đã được quản trị viên/phân xử xác nhận trên validation. Chọn `τ` đạt κ cao nhất, có kiểm tra số mẫu mỗi lớp và các chỉ số precision/recall để tránh ngưỡng suy biến. Việc tối đa hóa κ là tiêu chí chọn operating threshold đã được dùng trong một số quy trình thresholding; nó không phải quy tắc mặc định cho mọi bài toán. ([định nghĩa Cohen's κ](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.cohen_kappa_score.html), [ví dụ chọn ngưỡng tối đa hóa κ](https://pubs.acs.org/doi/10.1021/acs.jcim.1c00160)).

Thực hiện riêng cho hai nhánh:

1. Chọn `τ_text` bằng nhãn tham chiếu text-only: `text_trust_score ≥ τ_text` dự đoán `trustworthy_candidate`; thấp hơn là `text_not_confirmed` (không mặc định là suspicious).
2. Chọn `τ_image` bằng nhãn tham chiếu ảnh: `image_match_score ≥ τ_image` dự đoán `compatible_candidate`; thấp hơn là `mismatch_candidate` cần xác minh.
3. Mỗi thử ngưỡng phải dùng score của model không huấn luyện trên chính mẫu validation đang dùng để chọn ngưỡng. Tách theo product (và cân nhắc shop/thời gian); có thể dùng cross-validation theo nhóm trong tập development để ước lượng ngưỡng ổn định. Không dùng cùng dữ liệu để huấn luyện mô hình và chọn threshold vì có nguy cơ overfit. ([hướng dẫn chọn decision threshold](https://scikit-learn.org/stable/modules/classification_threshold.html)).
4. Chốt ngưỡng trên validation, lưu `threshold_version`, score/κ tại ngưỡng, tập/phiên bản dữ liệu và ngày hiệu chỉnh. Không thay ngưỡng sau khi xem kết quả test; dùng test một lần cho báo cáo cuối.

Ngưỡng được chọn là **giá trị score `τ` tại điểm tối đa hóa κ**, không phải “ngưỡng bằng κ”. Kappa giữa hai annotator để kiểm tra độ nhất quán guideline là một phép đo riêng; κ giữa dự đoán thresholded và nhãn adjudicated dùng để chọn/đánh giá quyết định mô hình. Báo cáo thêm confusion matrix, precision, recall, macro-F1 và tỷ lệ uncertain vì κ có thể nhạy với phân bố lớp. Nếu nhiều ngưỡng có κ tương đương, ưu tiên ngưỡng đáp ứng mục tiêu precision/recall đã xác định trước; nếu vẫn hòa, chọn quy tắc đơn giản và ghi lý do.

### 4.2 Quy tắc định tuyến đa phương thức

Ở đây `text_trust_score` cao ủng hộ nội dung phù hợp/đáng tin cậy; `image_match_score` cao ủng hộ ảnh tương thích với đúng sản phẩm/biến thể. Dùng ngưỡng đã khóa `τ_text` và `τ_image`:

| Text | Ảnh | Định tuyến |
|---|---|---|
| `text_trust_score ≥ τ_text` | `image_match_score < τ_image` | Tạo `media_product_mismatch_candidate`. Người kiểm tra phải xác nhận ảnh thật sự khác sản phẩm/biến thể, không phải do crop/góc chụp/ánh sáng. Chỉ sau khi xác nhận mới gán nhãn chính `suspicious` cùng nhãn phụ `media_product_mismatch`. |
| `text_trust_score < τ_text` | `image_match_score ≥ τ_image` | Gán tạm `uncertain`, chuyển quản trị viên quyết định. Ảnh khớp không đủ để chứng minh nội dung review đáng tin. |
| `text_trust_score < τ_text` | `image_match_score < τ_image` | Gán `uncertain`, chuyển quản trị viên; hai nhánh đều chưa cung cấp bằng chứng đủ để kết luận. |
| `text_trust_score ≥ τ_text` | `image_match_score ≥ τ_image` | Đưa ra `trustworthy_candidate`; người gán nhãn vẫn xác nhận theo guideline, không tự động coi là nhãn chuẩn. |
| Một score thiếu/lỗi hoặc không có ảnh tham chiếu | Bất kỳ | Không thay score thiếu bằng 0. Gán `uncertain`, chuyển quản trị viên nếu không thể phân loại bằng bằng chứng còn lại. |

Mọi review mang nhãn `uncertain` phải vào hàng chờ quản trị viên. Quản trị viên ghi quyết định cuối `trustworthy`, `suspicious` (kèm nhãn phụ hợp lệ), hoặc giữ `uncertain` nếu vẫn chưa đủ bằng chứng; lưu mã quản trị viên, phiên bản guideline và lý do. Score/threshold chỉ đề xuất tuyến xử lý, không tự xác nhận sự thật.

## 5. Luồng xử lý đồng thời và gán nhãn

```text
                         ┌─ Nhánh văn bản: chuẩn hóa/OCR xác nhận → text_trust_score ─┐
Review + review_id ──────┤                                                          ├─ Fusion → hàng rà soát
                         └─ Nhánh ảnh: kiểm tra ảnh/gallery đúng biến thể → image_match_score ┘
                                                                                      ↓
                                              Router: mismatch candidate / uncertain chờ quản trị viên / trustworthy candidate
                                                                                      ↓
                                              Người gán nhãn xác minh; quản trị viên quyết định mọi mẫu uncertain
```

1. Thu nhận review, screenshot, ảnh review và ảnh gallery; gắn cùng `review_id` và liên kết sản phẩm/biến thể.
2. Khởi chạy nhánh văn bản và nhánh hình ảnh song song. Hai nhánh không ghi đè dữ liệu hoặc điểm của nhau.
3. Mỗi nhánh trả score, status, phiên bản, bằng chứng và lỗi riêng.
4. Fusion chờ nhánh hoàn tất hoặc timeout; xử lý đúng trường hợp modality thiếu, không có ảnh tham chiếu hoặc lỗi OCR.
5. Ghi score, threshold version và route vào khu vực **machine outputs** tách với các cột nhãn của annotator.
6. Người gán nhãn xác minh các ứng viên mismatch; mọi `uncertain` được đưa vào hàng chờ quản trị viên và chỉ đóng sau quyết định quản trị viên. Không tự sinh nhãn cuối từ score.

Người gán nhãn nên nhập nhãn ban đầu trước khi thấy score. Khi cần nghiên cứu ảnh hưởng của gợi ý mô hình, ghi riêng lượt nhãn trước và sau khi xem score; không thay thế nhãn độc lập bằng nhãn sau gợi ý.

## 6. Nhãn cấp nhóm/pattern

Pattern là bằng chứng ở cấp sản phẩm/shop/nhóm và phải lưu tách biệt với nhãn một review. Một review trong cụm near-duplicate hoặc time-burst không tự động chuyển thành `suspicious`.

- **Near-duplicate candidate:** công cụ có thể tìm nhóm từ ba review trở lên có cosine similarity ký tự từ ngưỡng cấu hình (hiện baseline 0,85). Kết quả cần rà soát văn bản, nguồn, reviewer hash nếu có, cùng khả năng lặp lại hợp lệ như mẫu câu đánh giá phổ biến.
- **Time-burst candidate:** dùng cửa sổ và tỷ lệ đã cấu hình trong công cụ để tạo candidate. Phải kiểm tra lượng review nền, chiến dịch bán hàng, đợt giao hàng và thiếu dữ liệu thời gian trước khi diễn giải.
- **Coordinated group:** chưa gán nếu thiếu bằng chứng đa nguồn và định nghĩa thao tác rõ ràng.

Ghi `PatternRecord`, thành viên, scope, phương pháp/phiên bản và bằng chứng. Người phân xử quyết định liên hệ pattern với từng review; không lan truyền nhãn tự động cho cả nhóm.



## 7. Kiểm soát chất lượng gán nhãn

Double-annotate một phần dữ liệu và tính Cohen's κ giữa người gán nhãn để kiểm tra độ rõ/nhất quán của guideline; bất đồng được quản trị viên phân xử. Phép κ này không phải ngưỡng score. Việc chọn `τ_text`/`τ_image` dùng κ trên validation như Mục 4.1. Báo cáo tỷ lệ `uncertain`, kết quả theo lớp và provenance; lưu phiên bản guideline, model/threshold version và quyết định từng annotator/quản trị viên để tái lập.
