"""Image-to-seller-gallery comparison with duplicate and MobileCLIP baselines.

Scores are retrieval evidence, not probabilities or review-truth labels. Calibrate
thresholds on a product-disjoint validation set before interpreting statuses.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Protocol, Sequence
from urllib.parse import unquote, urlparse

from PIL import Image, ImageOps


class ImageEncoder(Protocol):
    model_name: str

    def encode(self, path: str | Path): ...


@dataclass
class Comparison:
    status: str
    similarity_score: float | None
    best_review_image: str | None
    best_seller_image: str | None
    model: str
    note: str = ""

    def to_dict(self):
        return asdict(self)


def _valid_images(paths: Sequence[str | Path], base_dir: str | Path | None = None) -> list[Path]:
    valid = []
    for raw in paths:
        value = str(raw).strip()
        if not value or value.startswith(("http://", "https://")):
            continue  # Remote URLs are references only; this module never downloads them.
        if value.startswith("file://"):
            value = unquote(urlparse(value).path)
            if len(value) > 2 and value[0] == "/" and value[2] == ":":
                value = value[1:]  # Windows file URI: /C:/...
        path = Path(value).expanduser()
        if not path.is_absolute() and base_dir is not None:
            path = Path(base_dir) / path
        path = path.resolve()
        if not path.is_file():
            continue
        try:
            with Image.open(path) as im:
                im.verify()
            valid.append(path)
        except (OSError, ValueError):
            continue
    return valid


def compare_images(
    review_images: Sequence[str | Path], seller_images: Sequence[str | Path], *,
    encoder: ImageEncoder | None = None,
    mismatch_threshold: float | None = None,
    compatible_threshold: float | None = None,
    base_dir: str | Path | None = None,
) -> Comparison:
    """Return the highest-scoring review/gallery pair; missing evidence stays unknown."""
    review_inputs, seller_inputs = list(review_images), list(seller_images)
    reviews = _valid_images(review_inputs, base_dir=base_dir)
    sellers = _valid_images(seller_inputs, base_dir=base_dir)
    model = getattr(encoder, "model_name", "ahash64")
    if not reviews:
        status = "processing_error" if review_inputs else "no_review_image"
        note = "Review image paths were supplied but none could be opened locally." if review_inputs else "No review image path is linked to this row."
        return Comparison(status, None, None, None, model, note)
    if not sellers:
        note = "Seller image paths were supplied but none could be opened locally." if seller_inputs else "No product/shop reference image path is linked to this row."
        return Comparison("no_seller_reference", None, None, str(reviews[0]), model, note)
    if encoder is None:
        model = "ahash64"
        def fingerprint(path):
            with Image.open(path) as im:
                small = ImageOps.grayscale(ImageOps.exif_transpose(im)).resize((8, 8))
                pixels = [small.getpixel((x, y)) for y in range(8) for x in range(8)]
            average = sum(pixels) / len(pixels)
            return [p > average for p in pixels]
        hashes = {p: fingerprint(p) for p in reviews + sellers}
        scored = [(1 - sum(a != b for a, b in zip(hashes[rp], hashes[sp])) / 64, rp, sp)
                  for rp in reviews for sp in sellers]
    else:
        import numpy as np
        scored = []
        vectors = {p: np.asarray(encoder.encode(p), dtype=float) for p in reviews + sellers}
        for rp in reviews:
            for sp in sellers:
                a, b = vectors[rp], vectors[sp]
                score = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))
                scored.append((score, rp, sp))
    score, review_path, seller_path = max(scored, key=lambda x: x[0])
    status = "uncertain"
    note = "Thresholds not calibrated; score is retrieval evidence only."
    if mismatch_threshold is not None and compatible_threshold is not None:
        if mismatch_threshold >= compatible_threshold:
            raise ValueError("mismatch_threshold must be lower than compatible_threshold")
        if score <= mismatch_threshold:
            status = "mismatch_candidate"
        elif score >= compatible_threshold:
            status = "compatible"
        note = "Thresholds supplied by caller; human review is still required."
    return Comparison(status, float(score), str(review_path), str(seller_path), model, note)


class MobileCLIPS0Encoder:
    """Optional MobileCLIP-S0 image tower wrapper (requires official ml-mobileclip)."""

    model_name = "mobileclip_s0"

    def __init__(self, checkpoint: str | Path, device: str = "cpu"):
        import torch
        import mobileclip
        self.torch = torch
        self.device = device
        self.model, _, self.preprocess = mobileclip.create_model_and_transforms(
            "mobileclip_s0", pretrained=str(checkpoint)
        )
        self.model = self.model.to(device).eval()

    def encode(self, path: str | Path):
        with Image.open(path) as im:
            tensor = self.preprocess(ImageOps.exif_transpose(im).convert("RGB")).unsqueeze(0).to(self.device)
        with self.torch.inference_mode():
            vec = self.model.encode_image(tensor).float()
            vec = self.torch.nn.functional.normalize(vec, dim=-1)
        return vec[0].cpu().numpy()
