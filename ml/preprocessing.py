"""Stage 1: Image preprocessing, perspective & orientation correction, cover region detection, and lighting normalization."""

from dataclasses import dataclass
from io import BytesIO
from typing import Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageOps


@dataclass
class PreprocessingResult:
    original_shape: Tuple[int, int, int]
    processed_shape: Tuple[int, int]
    blur_score: float
    brightness: float
    contrast: float
    is_acceptable_quality: bool
    cover_crop_applied: bool
    perspective_corrected: bool
    quality_issues: list[str]
    enhanced_gray: np.ndarray
    enhanced_bgr: np.ndarray


def decode_image_bytes(image_bytes: bytes) -> np.ndarray:
    """Decode raw image bytes into a BGR OpenCV ndarray, respecting EXIF orientation."""
    if not image_bytes:
        raise ValueError("Uploaded image payload is empty.")

    try:
        pil_img = Image.open(BytesIO(image_bytes))
        pil_img = ImageOps.exif_transpose(pil_img)
        rgb = np.array(pil_img.convert("RGB"))
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    except Exception:
        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError(
                "Unable to decode image file. Supported formats include PNG, JPEG, and WEBP."
            )
        return image


def resize_for_ocr(image: np.ndarray, max_dim: int = 1600, min_width: int = 720) -> np.ndarray:
    """Resize image proportionally so cover text is sharp and large enough for OCR."""
    height, width = image.shape[:2]
    if width < min_width and max(height, width) > 0:
        scale = min_width / float(width)
        new_w = int(round(width * scale))
        new_h = int(round(height * scale))
        return cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_CUBIC)

    longest = max(height, width)
    if longest > max_dim:
        scale = max_dim / float(longest)
        new_w = int(round(width * scale))
        new_h = int(round(height * scale))
        return cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA)

    return image


def _order_quad_points(pts: np.ndarray) -> np.ndarray:
    """Order 4 polygon vertices as: top-left, top-right, bottom-right, bottom-left."""
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def _four_point_transform(image: np.ndarray, pts: np.ndarray) -> Optional[np.ndarray]:
    """Perspective-warp a 4-corner book-cover quadrilateral into a flat upright rectangle."""
    rect = _order_quad_points(pts.astype("float32"))
    (tl, tr, br, bl) = rect

    width_a = float(np.linalg.norm(br - bl))
    width_b = float(np.linalg.norm(tr - tl))
    max_width = int(round(max(width_a, width_b)))

    height_a = float(np.linalg.norm(tr - br))
    height_b = float(np.linalg.norm(tl - bl))
    max_height = int(round(max(height_a, height_b)))

    if max_width < 200 or max_height < 200:
        return None
    aspect = max(max_width, max_height) / float(max(1, min(max_width, max_height)))
    if aspect > 3.5:
        return None

    dst = np.array(
        [
            [0, 0],
            [max_width - 1, 0],
            [max_width - 1, max_height - 1],
            [0, max_height - 1],
        ],
        dtype="float32",
    )
    matrix = cv2.getPerspectiveTransform(rect, dst)
    return cv2.warpPerspective(image, matrix, (max_width, max_height))


def _detect_book_cover_crop(bgr: np.ndarray) -> Tuple[Optional[np.ndarray], bool]:
    """
    Detect a single dominant 4-corner book cover and apply perspective correction.
    Skips cropping when multiple large book-sized rectangles appear side-by-side.
    """
    h, w = bgr.shape[:2]
    frame_area = float(h * w)
    if frame_area <= 0:
        return None, False

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 45, 140)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))
    closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None, False

    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:6]

    # Do not crop to a single contour if 2+ large book-sized regions exist in one image
    large_quads = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        ratio = area / frame_area
        if 0.18 <= ratio <= 0.92:
            peri = cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, 0.03 * peri, True)
            if len(approx) == 4:
                large_quads.append((ratio, approx.reshape(4, 2)))

    if len(large_quads) >= 2:
        return None, False

    for ratio, quad in large_quads:
        if ratio < 0.25:
            continue
        warped = _four_point_transform(bgr, quad)
        if warped is not None:
            return warped, True

    return None, False


def _normalize_lighting_bgr(bgr: np.ndarray, brightness: float) -> np.ndarray:
    """Apply adaptive gamma correction for dimly lit covers before CLAHE."""
    if brightness >= 75.0:
        return bgr
    gamma = 0.62 if brightness >= 45.0 else 0.48
    lut = np.array(
        [np.clip(((i / 255.0) ** gamma) * 255.0, 0, 255) for i in range(256)],
        dtype=np.uint8,
    )
    return cv2.LUT(bgr, lut)


def preprocess_cover_image(image_bytes: bytes) -> PreprocessingResult:
    """
    Run OpenCV preprocessing pipeline:
      1. Decode & EXIF orientation normalization
      2. Single-book cover detection & 4-point perspective warp
      3. Proportional resizing
      4. Low-light adaptive gamma normalization
      5. Grayscale conversion, bilateral denoising, & CLAHE contrast enhancement
      6. Quality validation (sharpness, brightness, contrast)
    """
    bgr = decode_image_bytes(image_bytes)
    original_shape = (int(bgr.shape[0]), int(bgr.shape[1]), int(bgr.shape[2]))

    cropped, perspective_corrected = _detect_book_cover_crop(bgr)
    cover_crop_applied = cropped is not None
    working_bgr = cropped if cropped is not None else bgr

    resized_bgr = resize_for_ocr(working_bgr)
    raw_gray = cv2.cvtColor(resized_bgr, cv2.COLOR_BGR2GRAY)

    # Measure raw quality before enhancement so blurry/dark warnings stay honest
    blur_score = float(cv2.Laplacian(raw_gray, cv2.CV_64F).var())
    brightness = float(np.mean(raw_gray))
    contrast = float(np.std(raw_gray))

    lit_bgr = _normalize_lighting_bgr(resized_bgr, brightness)
    lit_gray = cv2.cvtColor(lit_bgr, cv2.COLOR_BGR2GRAY)

    # Edge-preserving noise reduction
    denoised = cv2.bilateralFilter(lit_gray, d=7, sigmaColor=50, sigmaSpace=50)

    # Adaptive local contrast enhancement (CLAHE)
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    enhanced_gray = clahe.apply(denoised)

    # Contrast-enhanced BGR for color-aware EasyOCR
    lab = cv2.cvtColor(lit_bgr, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    l_enhanced = clahe.apply(l_ch)
    enhanced_bgr = cv2.cvtColor(cv2.merge((l_enhanced, a_ch, b_ch)), cv2.COLOR_LAB2BGR)

    issues: list[str] = []
    if resized_bgr.shape[0] < 120 or resized_bgr.shape[1] < 120:
        issues.append("Image resolution is too small for reliable book cover recognition.")
    if blur_score < 20.0:
        issues.append(
            f"Image appears blurry (sharpness score {blur_score:.1f} < 20.0). Hold the book steady and recapture."
        )
    if brightness < 25.0:
        issues.append("Image is very dark; improve lighting on the book cover.")
    elif brightness > 245.0:
        issues.append("Image is overexposed or nearly blank.")
    if contrast < 10.0:
        issues.append("Very low contrast detected; ensure cover text is clearly visible.")

    return PreprocessingResult(
        original_shape=original_shape,
        processed_shape=(int(enhanced_gray.shape[0]), int(enhanced_gray.shape[1])),
        blur_score=round(blur_score, 2),
        brightness=round(brightness, 2),
        contrast=round(contrast, 2),
        is_acceptable_quality=len(issues) == 0,
        cover_crop_applied=cover_crop_applied,
        perspective_corrected=perspective_corrected,
        quality_issues=issues,
        enhanced_gray=enhanced_gray,
        enhanced_bgr=enhanced_bgr,
    )
