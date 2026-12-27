# Đối chiếu ảnh ReviewGuard VN

Triển khai chính: `src/reviewguard/image_compare.py`. File `img_processed/image_compare.py` giữ import tương thích cho code cũ.

Web tự so ảnh khi lưu: ảnh khách ở `cus_img/`, ảnh shop ở `product_img/`, ghép bằng các đường dẫn được liên kết trong review. Đọc được đường dẫn cũ trong `customer_img/`. Không ghép theo vị trí file trong thư mục.

Xem [hướng dẫn tên ảnh, chạy và kiểm thử](../docs/IMAGE_COLLECTION.md).

Baseline mặc định `ahash64` dùng Pillow, không cần tải mô hình. Điểm là mức giống bố cục sáng/tối, không phải xác suất review thật. MobileCLIP là tùy chọn, cần thư viện và checkpoint riêng. Không có ngưỡng mặc định để tự gán nhãn.
