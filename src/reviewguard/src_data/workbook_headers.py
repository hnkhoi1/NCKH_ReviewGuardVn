"""Vietnamese workbook header mapping and optional adjudication headers."""

HEADER_MAP = {
    "review_id": "Mã đánh giá",
    "review_number": "Số thứ tự review",
    "product_number": "Số thứ tự sản phẩm",
    "platform": "Sàn thương mại điện tử",
    "source": "Nguồn thu thập",
    "source_dataset": "Tên bộ dữ liệu",
    "source_label": "Nhãn gốc từ nguồn",
    "source_record_id": "Mã bản ghi nguồn",
    "original_split": "Tập/sheet gốc",
    "product_id": "Mã sản phẩm",
    "product_name": "Tên sản phẩm",
    "source_url": "Link sản phẩm nguồn",
    "variant_id": "Mã phân loại/biến thể",
    "seller_id": "Mã shop/người bán",
    "posted_at": "Ngày đăng đánh giá",
    "collection_date": "Ngày thu thập",
    "reviewer_id_hash": "Mã người đánh giá đã băm",
    "helpful_votes": "Lượt hữu ích",
    "review_text": "Văn bản đánh giá đã xác nhận",
    "star_rating": "Số sao (1–5)",
    "has_media": "Có ảnh/video?",
    "review_image_uris": "Đường dẫn ảnh review",
    "seller_product_uris": "Đường dẫn ảnh sản phẩm/shop",
    "image_comparison_status": "Trạng thái đối chiếu ảnh",
    "image_similarity_score": "Điểm tương đồng ảnh",
    "best_review_image_uri": "Ảnh review khớp nhất",
    "best_seller_image_uri": "Ảnh tham chiếu shop khớp nhất",
    "image_comparison_model": "Mô hình so sánh ảnh",
    "image_comparison_notes": "Ghi chú so sánh ảnh",
    "main_label": "Nhãn chính",
    "sub_labels": "Nhãn phụ",
    "annotator_id": "Mã người gán nhãn",
    "guideline_version": "Phiên bản hướng dẫn",
    "annotator_confidence": "Độ tự tin người gán nhãn (0–1)",
    "notes": "Ghi chú gán nhãn",
}

OPTIONAL_ANNOTATION_HEADERS = {
    "adjudicated_label": "Nhãn cuối sau phân xử",
    "adjudicated_sub_labels": "Nhãn phụ sau phân xử",
    "adjudicator_id": "Mã người phân xử",
    "adjudication_notes": "Ghi chú phân xử",
}

SECOND_ANNOTATION_HEADERS = {
    "second_annotator_id": "Mã người gán nhãn thứ hai",
    "second_main_label": "Nhãn chính người thứ hai",
    "second_sub_labels": "Nhãn phụ người thứ hai",
    "second_annotator_confidence": "Độ tự tin người thứ hai (0–1)",
    "second_notes": "Ghi chú người thứ hai",
    "second_guideline_version": "Phiên bản hướng dẫn người thứ hai",
}

# Accepted input spellings; exports always use HEADER_MAP in the order above.
INPUT_ALIASES = {
    "review_text": ("text", "review", "Comment", "content"),
    "star_rating": ("rating", "Rating"),
    "posted_at": ("Thời gian đăng đánh giá", "CommentDate"),
    "product_id": ("ProductId", "Mã sản phẩm nội bộ"),
    "seller_id": ("ShopId", "Mã shop nội bộ"),
    "review_image_uris": ("Ảnh review", "review_image_paths", "CommentImages"),
    "seller_product_uris": ("Ảnh sản phẩm", "seller_image_paths", "ProductImage"),
    "source_record_id": ("source_review_id", "CommentId"),
    "source_label": ("label",),
}
