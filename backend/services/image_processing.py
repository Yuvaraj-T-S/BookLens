"""Book-cover detection, perspective correction, and image enhancement."""

import cv2
import numpy as np


def _order_points(points: np.ndarray) -> np.ndarray:
    rect = np.zeros((4, 2), dtype="float32")
    sums, diffs = points.sum(axis=1), np.diff(points, axis=1).ravel()
    rect[0], rect[2] = points[np.argmin(sums)], points[np.argmax(sums)]
    rect[1], rect[3] = points[np.argmin(diffs)], points[np.argmax(diffs)]
    return rect


def crop_book_cover(image_bytes: bytes) -> bytes:
    """Detect the largest book-like quadrilateral; enhance it and encode JPEG."""
    array = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(array, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("The uploaded file is not a readable image")

    height, width = image.shape[:2]
    scale = min(1.0, 1000 / max(height, width))
    sample = cv2.resize(image, None, fx=scale, fy=scale) if scale < 1 else image.copy()
    gray = cv2.cvtColor(sample, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blur, 35, 110)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=1)
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)

    quad = None
    sample_area = sample.shape[0] * sample.shape[1]
    for contour in contours[:20]:
        if cv2.contourArea(contour) < sample_area * 0.12:
            continue
        perimeter = cv2.arcLength(contour, True)
        approximation = cv2.approxPolyDP(contour, 0.02 * perimeter, True)
        if len(approximation) == 4 and cv2.isContourConvex(approximation):
            quad = _order_points(approximation.reshape(4, 2).astype("float32") / scale)
            break

    if quad is not None:
        top_left, top_right, bottom_right, bottom_left = quad
        out_w = int(max(np.linalg.norm(bottom_right - bottom_left), np.linalg.norm(top_right - top_left)))
        out_h = int(max(np.linalg.norm(top_right - bottom_right), np.linalg.norm(top_left - bottom_left)))
        if out_w > 40 and out_h > 40:
            target = np.array([[0, 0], [out_w - 1, 0], [out_w - 1, out_h - 1], [0, out_h - 1]], dtype="float32")
            image = cv2.warpPerspective(image, cv2.getPerspectiveTransform(quad, target), (out_w, out_h))

    # Local contrast improves OCR while retaining the captured cover itself.
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    l_channel, a_channel, b_channel = cv2.split(lab)
    l_channel = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(l_channel)
    image = cv2.cvtColor(cv2.merge((l_channel, a_channel, b_channel)), cv2.COLOR_LAB2BGR)
    ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 92])
    if not ok:
        raise ValueError("Could not process the uploaded image")
    return encoded.tobytes()
