"""Stage 3: Optical Character Recognition (OCR) using EasyOCR with orientation fallback."""

from dataclasses import dataclass
from pathlib import Path
import threading
from typing import List, Tuple

import cv2
import numpy as np

EASYOCR_MODELS_DIR = Path(__file__).resolve().parent / "models" / "easyocr"

_READER_LOCK = threading.Lock()
_READER_INSTANCE = None


@dataclass
class OcrLine:
    text: str
    confidence: float
    bbox: List[List[float]]
    height: float
    y_center: float


@dataclass
class OcrResult:
    lines: List[OcrLine]
    raw_text: List[str]
    mean_confidence: float
    ocr_engine: str
    applied_rotation_deg: int = 0


def _get_easyocr_reader():
    """Lazy-load a singleton EasyOCR reader for English cover text."""
    global _READER_INSTANCE
    if _READER_INSTANCE is None:
        with _READER_LOCK:
            if _READER_INSTANCE is None:
                import easyocr

                EASYOCR_MODELS_DIR.mkdir(parents=True, exist_ok=True)
                _READER_INSTANCE = easyocr.Reader(
                    ["en"],
                    gpu=False,
                    verbose=False,
                    model_storage_directory=str(EASYOCR_MODELS_DIR),
                    user_network_directory=str(EASYOCR_MODELS_DIR),
                )
    return _READER_INSTANCE


def is_easyocr_available() -> Tuple[bool, str]:
    """Check whether EasyOCR and its backend dependencies can be imported."""
    try:
        import easyocr  # noqa: F401
        return True, "EasyOCR is installed."
    except Exception as exc:
        return False, f"EasyOCR unavailable: {exc}"


def _parse_easyocr_detections(raw_detections) -> List[OcrLine]:
    parsed: List[OcrLine] = []
    for bbox, text, conf in raw_detections:
        cleaned = " ".join(str(text).split()).strip()
        if not cleaned:
            continue
        ys = [float(pt[1]) for pt in bbox]
        height = max(ys) - min(ys) if ys else 0.0
        y_center = (max(ys) + min(ys)) / 2.0 if ys else 0.0
        parsed.append(
            OcrLine(
                text=cleaned,
                confidence=round(float(conf), 4),
                bbox=[[float(pt[0]), float(pt[1])] for pt in bbox],
                height=round(height, 2),
                y_center=round(y_center, 2),
            )
        )
    parsed.sort(key=lambda item: (item.y_center, item.bbox[0][0] if item.bbox else 0.0))
    return parsed


def _score_ocr_pass(lines: List[OcrLine]) -> float:
    if not lines:
        return 0.0
    total_chars = sum(len(l.text) for l in lines)
    mean_conf = sum(l.confidence for l in lines) / len(lines)
    return mean_conf * min(total_chars, 120)


def extract_text_from_image(
    enhanced_bgr: np.ndarray,
    enhanced_gray: np.ndarray | None = None,
) -> OcrResult:
    """
    Run EasyOCR on the preprocessed book cover image.
    - Tries enhanced BGR (and enhanced grayscale if few lines found).
    - If orientation looks sideways/upside-down (0-1 lines or very low confidence),
      tries 90/270/180-degree rotations and keeps the best-scoring pass.
    """
    reader = _get_easyocr_reader()

    lines = _parse_easyocr_detections(reader.readtext(enhanced_bgr, detail=1, paragraph=False))
    best_rotation = 0

    if len(lines) < 2 and enhanced_gray is not None:
        gray_lines = _parse_easyocr_detections(
            reader.readtext(enhanced_gray, detail=1, paragraph=False)
        )
        if _score_ocr_pass(gray_lines) > _score_ocr_pass(lines):
            lines = gray_lines

    # Orientation fallback only if initial reading produced minimal or low-confidence text
    initial_mean_conf = (
        sum(l.confidence for l in lines) / len(lines) if lines else 0.0
    )
    if len(lines) <= 1 or initial_mean_conf < 0.35:
        best_score = _score_ocr_pass(lines)
        rotations = [
            (90, cv2.ROTATE_90_CLOCKWISE),
            (270, cv2.ROTATE_90_COUNTERCLOCKWISE),
            (180, cv2.ROTATE_180),
        ]
        for deg, rot_flag in rotations:
            rotated_bgr = cv2.rotate(enhanced_bgr, rot_flag)
            rot_lines = _parse_easyocr_detections(
                reader.readtext(rotated_bgr, detail=1, paragraph=False)
            )
            rot_score = _score_ocr_pass(rot_lines)
            if rot_score > best_score * 1.25 and len(rot_lines) >= 2:
                lines = rot_lines
                best_score = rot_score
                best_rotation = deg

    raw_text = [line.text for line in lines]
    mean_conf = (
        round(sum(line.confidence for line in lines) / len(lines), 4)
        if lines
        else 0.0
    )

    return OcrResult(
        lines=lines,
        raw_text=raw_text,
        mean_confidence=mean_conf,
        ocr_engine="EasyOCR",
        applied_rotation_deg=best_rotation,
    )
