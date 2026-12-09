"""Stage 2: Text region detection on preprocessed book cover images using OpenCV."""

from dataclasses import dataclass
from typing import List

import cv2
import numpy as np


@dataclass
class TextRegion:
    x: int
    y: int
    width: int
    height: int
    area: int


def detect_text_regions(enhanced_gray: np.ndarray, max_regions: int = 40) -> List[TextRegion]:
    """
    Detect candidate text bounding boxes using Sobel gradient + morphological closing.
    Used to inspect text layout density and guide diagnostics prior to EasyOCR.
    """
    h, w = enhanced_gray.shape[:2]

    # Emphasize horizontal stroke density typical of book titles, authors, and ISBN lines
    grad_x = cv2.Sobel(enhanced_gray, ddepth=cv2.CV_32F, dx=1, dy=0, ksize=3)
    grad_x = cv2.convertScaleAbs(grad_x)

    # Adaptive / Otsu thresholding on horizontal gradient magnitude
    blurred = cv2.GaussianBlur(grad_x, (5, 5), 0)
    _, binary = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    # Connect nearby glyphs into word/line blocks
    kernel_w = max(15, int(w * 0.025))
    kernel_h = max(3, int(h * 0.006))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kernel_w, kernel_h))
    closed = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    regions: List[TextRegion] = []
    min_w = max(20, int(w * 0.03))
    min_h = max(10, int(h * 0.015))
    max_area = int(w * h * 0.65)

    for cnt in contours:
        x, y, rw, rh = cv2.boundingRect(cnt)
        area = rw * rh
        if rw < min_w or rh < min_h or area > max_area:
            continue
        aspect_ratio = rw / float(max(rh, 1))
        if aspect_ratio < 0.8:
            continue
        regions.append(TextRegion(x=int(x), y=int(y), width=int(rw), height=int(rh), area=int(area)))

    # Sort top-to-bottom, left-to-right (natural reading order)
    regions.sort(key=lambda r: (r.y, r.x))
    return regions[:max_regions]
