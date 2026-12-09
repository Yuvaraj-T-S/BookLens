"""BookLens adapter for the project's computer-vision OCR pipeline."""

from ml.metadata_extraction import extract_structured_metadata
from ml.ocr import extract_text_from_image
from ml.preprocessing import preprocess_cover_image


def extract_metadata(image_bytes: bytes) -> dict:
    """Extract editable book metadata using ML preprocessing and local EasyOCR weights.

    This deliberately runs only local image processing/OCR/metadata extraction.
    The optional Google Books/Open Library lookup in ``ml.pipeline`` is not
    called by the admin scan endpoint.
    """
    prepared = preprocess_cover_image(image_bytes)
    recognized = extract_text_from_image(prepared.enhanced_bgr, prepared.enhanced_gray)
    metadata = extract_structured_metadata(recognized.lines)

    return {
        "title": metadata.title,
        "author": metadata.author,
        "publisher": metadata.publisher,
        "isbn": metadata.isbn,
        "edition": metadata.edition or "",
        "text": recognized.raw_text,
        "confidence": metadata.confidence,
        "ocr_confidence": recognized.mean_confidence,
        "quality": {
            "is_acceptable": prepared.is_acceptable_quality,
            "issues": prepared.quality_issues,
            "blur_score": prepared.blur_score,
            "brightness": prepared.brightness,
            "contrast": prepared.contrast,
            "cover_crop_applied": prepared.cover_crop_applied,
            "perspective_corrected": prepared.perspective_corrected,
            "rotation_degrees": recognized.applied_rotation_deg,
        },
    }
