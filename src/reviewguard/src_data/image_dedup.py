"""Conservative, color-aware similarity for reusing seller reference images."""
from math import sqrt

from PIL import Image, ImageChops, ImageOps, ImageStat

PRODUCT_DUPLICATE_THRESHOLD = 0.90


def product_image_similarity(first, second):
    """Return 0..1 similarity: min(aspect agreement, 1 - normalized RGB RMSE).

    EXIF orientation is applied and images are resized onto a 128px white canvas.
    This detects aligned near-duplicates, not semantic product equivalence.
    Animated images are reused only when their complete files are identical.
    """
    if first.read_bytes() == second.read_bytes():
        return 1.0
    with Image.open(first) as left, Image.open(second) as right:
        if getattr(left, 'n_frames', 1) > 1 or getattr(right, 'n_frames', 1) > 1:
            return 0.0
        prepared = []
        ratios = []
        for original in (left, right):
            oriented = ImageOps.exif_transpose(original).convert('RGBA')
            ratios.append(oriented.width / oriented.height)
            background = Image.new('RGBA', oriented.size, 'white')
            background.alpha_composite(oriented)
            prepared.append(ImageOps.pad(background.convert('RGB'), (128, 128), color='white'))
        channel_rms = ImageStat.Stat(ImageChops.difference(*prepared)).rms
        pixel_similarity = 1.0 - sqrt(sum(value**2 for value in channel_rms) / 3) / 255
        aspect_similarity = min(ratios) / max(ratios)
        return max(0.0, min(aspect_similarity, pixel_similarity))


def find_duplicate(source, candidates, threshold=PRODUCT_DUPLICATE_THRESHOLD):
    """Pick the closest readable candidate; never reuse a missing/broken file."""
    best = None
    for uri, path in candidates:
        try:
            # Verify before the exact-byte shortcut so a broken legacy file is not reused.
            with Image.open(path) as image:
                image.verify()
            score = product_image_similarity(source, path)
        except (OSError, ValueError):
            continue
        if score >= threshold and (best is None or score > best[1]):
            best = (uri, score)
    return best
