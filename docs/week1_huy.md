# ReviewGuard VN · Tuần 1 của Nguyễn Nhật Huy

Tuần 1 từ 30/11 đến 06/12/2026. Kiểm tra lại ngày 13/12/2026 trên Linux, Python 3.12.16, MLflow 3.18.1 và scikit-learn 1.10.0.

## 1. Kết quả chạy thử

Mã nguồn tại `f419532d7d4007627abedef8538a7b6da2f71d94` đã có hướng dẫn cài đặt, quy ước Git, cấu trúc dữ liệu, cấu hình, mã huấn luyện và MLflow cục bộ. Hai kiểm thử ban đầu đều đạt. Hai kiểm thử mới kiểm tra cách chia dữ liệu mẫu và bản ghi MLflow của lệnh huấn luyện thực tế.

| Nội dung | Kết quả kiểm tra lại |
| --- | --- |
| Mô hình | TF-IDF ký tự với n-gram 2–5 và Logistic Regression |
| Cấu hình | [baseline_tfidf_lr.yaml](../configs/baseline_tfidf_lr.yaml), seed 42 |
| Dữ liệu tổng hợp | 427 đánh giá, 40 sản phẩm, 76 đánh giá có nhãn 1 |
| Huấn luyện | 303 đánh giá, 28 sản phẩm, 56 nhãn 1 |
| Kiểm thử | 124 đánh giá, 12 sản phẩm, 20 nhãn 1 |
| MLflow | `baseline-content` → `tfidf-char-lr` → `FINISHED` |
| Run ID ngày 13/12 | `cdd7dd4637924f7183639bf54f4e5513` |
| SHA-256 của CSV mẫu trên Linux | `136d292951523160bc652a1a07a1336b16a38c51e2890b528523e04f14b39433` |
| Chỉ số làm tròn 4 chữ số | Precision, recall, F1, macro-F1, PR-AUC và ROC-AUC đều bằng 1,0000 |
| Kiểm thử sau khi bổ sung | 4/4 đạt |

**Vì sao điểm cao?** Hai tập không có mã sản phẩm chung, nhưng bộ sinh chỉ tạo ra 15 nội dung khác nhau trong lần chạy này. Cả 124 dòng kiểm thử đều có văn bản xuất hiện trong tập huấn luyện. Điểm trên chỉ xác nhận quy trình chạy được. Khi đánh giá dữ liệu thật, cần đo cả mức trùng văn bản giữa hai tập trước khi diễn giải kết quả.

## 2. Cách tái lập trên PowerShell

Chạy từ thư mục gốc sau khi cài môi trường theo [README](../README.md). Dữ liệu mẫu đã có trong repo. Lệnh tạo mẫu bên dưới ghi lại tệp mẫu, chỉ dùng khi cần tạo lại.

```powershell
# .\.venv\Scripts\python.exe scripts/make_sample_data.py
.\.venv\Scripts\python.exe -m pytest -q
$env:MLFLOW_TRACKING_URI = "sqlite:///mlflow.db"
.\.venv\Scripts\python.exe scripts/train_baseline.py --config configs/baseline_tfidf_lr.yaml
.\.venv\Scripts\mlflow.exe ui --backend-store-uri sqlite:///mlflow.db --host 127.0.0.1 --port 5000
```

Kiểm thử tự động dùng SQLite và thư mục lưu tệp tạm riêng. Lệnh huấn luyện thủ công tạo run mới trên máy đang chạy. Mở [MLflow cục bộ](http://127.0.0.1:5000), vào **Experiments → baseline-content** và chọn lần chạy **tfidf-char-lr** mới nhất.

- **Parameters** hiển thị `data.seed`, `data.group_col`, `n_train`, `n_test`. **Metrics** có sáu chỉ số trong bảng.
- **Tags** có `git_commit` và `data_sha256`. Đối chiếu bằng `git rev-parse HEAD` và `Get-FileHash data/sample/synthetic_reviews.csv -Algorithm SHA256` tại thời điểm chạy. **Artifacts** chứa bản YAML đã dùng.
- Run ID thay đổi sau mỗi lần chạy. Khác biệt xuống dòng giữa Windows và Linux cũng có thể làm đổi mã băm. Ghi lại ID trên máy để đối chiếu và giữ `mlflow.db`, `mlruns/` ở máy cục bộ.

## 3. Khảo sát và đối chiếu tài liệu

[Bảng khảo sát tuần 1](literature/week1_huy.csv) có hai dòng đối chiếu trực tiếp với bài gốc. Mã trong ngoặc vuông theo mục 8 của đề cương BM02. Mã P theo [bảng 16 bài ở commit b0b4f0e](https://github.com/hnkhoi1/NCKH_ReviewGuardVn/blob/b0b4f0e5b26796d32cd097bc910eff005740c32c/docs/literature/paper_table.csv) trên nhánh `docs/literature-survey`. Khi gộp vào bảng chung, cập nhật P01 và P06 để tránh lặp hai bài.

- **[1] Jindal và Liu.** Câu lặp có thể giúp tìm cụm đáng xem xét. Trong dữ liệu mẫu, ngay cả những câu có nhãn 0 cũng lặp lại. Vì vậy cần kiểm tra thêm bối cảnh trước khi coi một cụm là dấu hiệu gian lận.
- **[13] ViSpamReviews.** Phát hiện spam và xác định loại spam có độ khó khác nhau. Nhóm nên đo riêng hai bài toán và rà soát các trường hợp chỉ nhắc thương hiệu khi chuyển sang hệ nhãn của dự án.

### Đề xuất chia việc để hai thành viên xác nhận

Timeline dự kiến 14 bài, mỗi người 7 bài. BM02 có 15 mục. Đề xuất giữ đủ 15 mục, cùng kiểm tra thêm [10] vì P11 trình bày công trình khác về HDBSCAN. Các nhóm đề xuất gồm A (spam và dữ liệu), B (mô hình ngôn ngữ và biểu diễn câu), C (phân tích cụm, bất thường và giải thích). Cột người đọc là đề xuất phân công, không biểu thị tiến độ cá nhân của Khôi.

| BM02 | Chủ đề | Mã trong bảng 16 bài | Nhóm | Người đọc đề xuất |
| --- | --- | --- | --- | --- |
| [1] | Jindal & Liu, 2008 · Opinion spam | P01 | A | Huy |
| [2] | Ribeiro và cộng sự, 2016 · LIME | P16 | C | Khôi |
| [3] | Mukherjee và cộng sự, 2012 · Nhóm người đánh giá giả | P03 | A | Khôi |
| [4] | Rayana & Akoglu, 2015 · SpEagle | P04 | A | Khôi |
| [5] | Salminen và cộng sự, 2022 · Đánh giá do máy tạo | P05 | A | Huy |
| [6] | Nguyen & Nguyen, 2020 · PhoBERT | P08 | B | Huy |
| [7] | Nguyen và cộng sự, 2023 · ViSoBERT | Chưa có | B | Huy |
| [8] | Conneau và cộng sự, 2020 · XLM-R | P09 | B | Huy |
| [9] | Reimers & Gurevych, 2019 · Sentence-BERT | P10 | B | Huy |
| [10] | McInnes, Healy & Astels, 2017 · Phần mềm hdbscan | Chưa có | C | Cả hai |
| [11] | Liu, Ting & Zhou, 2008 · Isolation Forest | P12 | C | Khôi |
| [12] | Lundberg & Lee, 2017 · SHAP | P15 | C | Khôi |
| [13] | Dinh, Luu & Nguyen, 2022 · ViSpamReviews | P06 | A | Huy |
| [14] | Kleinberg, 2002 · Phát hiện đợt tăng đột biến | P13 | C | Khôi |
| [15] | Blondel và cộng sự, 2008 · Louvain | P14 | C | Khôi |

Có 13 bài khớp trực tiếp. Ba bài bổ sung trong bảng chung là P02 (Ott, 2011), P07 (Dinh & Luu, 2024) và P11 (Campello và cộng sự, 2013). P13 là bài về đợt tăng đột biến. Khi trích dẫn ViSpamReviews trong đề cương, dùng [13] tương ứng với P06.
