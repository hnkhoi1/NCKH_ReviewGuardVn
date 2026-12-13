# Huy và Khôi làm việc với Git

Mỗi nhiệm vụ có một nhánh ngắn hạn và một Pull Request (PR) vào `main`. Người viết mô tả cách kiểm tra. Người còn lại xem thay đổi và duyệt trước khi gộp. Hai bạn dùng chung `main` làm mốc ổn định. Chỉ cần tạo nhánh khi bắt đầu làm việc.

## 1. Nhận nhiệm vụ

Tạo Issue từ mẫu **Nhiệm vụ nghiên cứu** hoặc **Báo lỗi**, ghi mục tiêu, đầu ra và người phụ trách. Xem [bản đồ dự án](docs/PROJECT_MAP.md) để chọn đúng thư mục.

| Nhánh ví dụ | Mục đích |
| --- | --- |
| `feature/review-scraper` | Thêm chức năng thu thập |
| `fix/missing-product-id` | Sửa lỗi dữ liệu |
| `docs/literature-survey` | Cập nhật khảo sát tài liệu |
| `experiment/tfidf-word` | Thay đổi mã hoặc cấu hình cho một giả thuyết |
| `chore/khung-nckh` | Cập nhật công cụ làm việc và CI |

Các lần thử tham số trong cùng một nghiên cứu dùng run MLflow riêng. Khi đã báo cáo kết quả, giữ nguyên tệp cấu hình đó và tạo bản mới cho lần thay đổi tiếp theo.

## 2. Bắt đầu từ main mới nhất

Mở PowerShell ở thư mục gốc. Nếu `git status --short` có dòng thay đổi, kiểm tra và lưu công việc đang làm trên đúng nhánh trước khi chuyển. Với dữ liệu thật, giữ bản sao riêng ngoài repo.

```powershell
git status --short
git switch main
git pull --ff-only origin main
git switch -c feature/review-scraper
```

Đổi tên nhánh ví dụ theo nhiệm vụ. Nếu nhánh đã có trên máy, dùng `git switch ten-nhanh`. Nếu nhánh chỉ có trên GitHub, dùng `git fetch origin` rồi `git switch --track origin/ten-nhanh`.

## 3. Kiểm tra và gửi

Cài môi trường theo [README](README.md) cho mỗi thư mục làm việc mới. Ví dụ dưới đây áp dụng khi bạn chỉ sửa `tests/test_schema.py` trên nhánh tương ứng. Thay đường dẫn và nội dung commit theo việc thực tế.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
git status --short
git add -- tests/test_schema.py
.\.venv\Scripts\python.exe scripts/check_git_files.py
git diff --cached --check
git diff --cached --stat
git diff --cached
```

Bấm Q nếu Git mở màn hình xem diff. Nếu chọn nhầm tệp, dùng `git restore --staged -- ten-tep` để bỏ chọn và giữ nguyên nội dung. Kiểm tra lại trước khi commit. Công cụ chỉ rà đường dẫn đã được Git theo dõi, không đọc nội dung tìm thông tin cá nhân. Đọc [chính sách dữ liệu](docs/DATA_POLICY.md).

```powershell
git branch --show-current
git commit -m "Test the review schema"
git push -u origin HEAD
```

Chỉ chạy lệnh push trên nhánh nhiệm vụ của mình. Nếu nhiều người cùng sửa một nhánh, thống nhất trước khi đồng bộ. Khi bị từ chối push, xem lịch sử và trao đổi với người còn lại. Tránh force push.

## 4. Duyệt và gộp

1. Vào **Pull requests → New pull request**. Chọn base `main`, compare là nhánh nhiệm vụ. Xem **Files changed**.
2. Điền mẫu PR, liên kết Issue, ghi số test thực chạy. Nếu có thí nghiệm, ghi tên run, config, loại dữ liệu và kết quả. Xem [hướng dẫn MLflow](docs/EXPERIMENT_TRACKING.md).
3. Người còn lại xem code và chạy lại khi cần. Nếu có lỗi, tác giả sửa rồi commit và push tiếp trên cùng nhánh. PR tự cập nhật.
4. Chờ **ReviewGuard checks** đạt và một người duyệt. Chọn **Squash and merge** nếu repo cho phép, hoặc **Merge pull request**. Chỉ xóa nhánh đã gộp khi không còn công việc cần giữ.
5. Trên máy mỗi người, kiểm tra thay đổi cục bộ rồi chuyển về `main` và chạy `git pull --ff-only origin main`.

### Khi main đã thay đổi trong lúc làm

Trên nhánh nhiệm vụ đã lưu hết thay đổi, chạy `git fetch origin` rồi `git merge origin/main`. Nếu có xung đột, xem `git status`, sửa từng tệp, thêm lại đúng tệp và chạy `git merge --continue`. Có thể hủy lần gộp đang dở bằng `git merge --abort`. Kiểm thử lại rồi push.

### Chỉ thực hiện khi chuyển sang khung mới

Cả hai sao lưu `data/raw/dataset.xlsx` ra thư mục riêng ngoài repo **trước khi lấy bản main đã bỏ theo dõi tệp**. Kiểm tra mã băm bản sao. Sau cập nhật, có thể chép lại vào `data/raw/` nếu được phép dùng. Lệnh `git ls-files -- data/raw/dataset.xlsx` phải không có đầu ra. Việc bỏ theo dõi giữ nguyên lịch sử cũ.
