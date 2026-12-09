"""Unified AI/ML book recognition pipeline orchestrator."""

from dataclasses import dataclass, field
import time
from typing import Any, Dict, List, Optional

from ml.book_identification import IdentifiedBookResult, identify_book_from_metadata
from ml.classification import ClassificationResult, classify_book_subject, is_model_trained
from ml.metadata_extraction import ExtractedMetadata, extract_structured_metadata
from ml.ocr import OcrResult, extract_text_from_image, is_easyocr_available
from ml.preprocessing import PreprocessingResult, preprocess_cover_image
from ml.text_detection import TextRegion, detect_text_regions


@dataclass
class PipelineOutput:
    processing_status: str  # "completed" | "needs_manual_verification" | "no_text_detected"
    extracted_text: List[str]
    identified_book: Dict[str, Any]
    predicted_subject: Optional[str]
    predicted_category: Optional[str]
    confidence_scores: Dict[str, float]
    requires_manual_verification: bool
    classifier_trained: bool
    quality_metrics: Dict[str, Any]
    detected_text_regions_count: int
    identification_source: str
    match_certainty: str
    top_category_predictions: List[Dict[str, float | str]] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    processing_time_ms: int = 0


def get_pipeline_health() -> Dict[str, Any]:
    easyocr_ok, easyocr_msg = is_easyocr_available()
    model_ok = is_model_trained()
    try:
        import cv2  # noqa: F401
        opencv_ok = True
    except Exception:
        opencv_ok = False

    return {
        "opencv_available": opencv_ok,
        "easyocr_available": easyocr_ok,
        "easyocr_message": easyocr_msg,
        "classifier_trained": model_ok,
        "ml_pipeline_ready": bool(opencv_ok and easyocr_ok),
    }


def process_book_cover_bytes(
    image_bytes: bytes,
    *,
    enable_external_lookup: bool = True,
) -> PipelineOutput:
    """
    Execute Stages 1-6 on real uploaded image bytes:
      1. OpenCV preprocessing & quality check
      2. OpenCV text region detection
      3. EasyOCR text extraction
      4. Structured bibliographic metadata extraction (ISBN, title, author, publisher)
      5. Google Books & Open Library metadata verification
      6. Scikit-learn TF-IDF subject classification
    """
    started = time.perf_counter()
    warnings: List[str] = []

    # Stage 1: Image Preprocessing
    prep: PreprocessingResult = preprocess_cover_image(image_bytes)
    if not prep.is_acceptable_quality:
        warnings.extend(prep.quality_issues)

    # Stage 2: Text Region Detection
    regions: List[TextRegion] = detect_text_regions(prep.enhanced_gray)

    # Stage 3: EasyOCR Extraction
    ocr: OcrResult = extract_text_from_image(prep.enhanced_bgr, prep.enhanced_gray)

    if not ocr.raw_text:
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        warnings.append(
            "No readable text was detected on the uploaded image. Ensure the book cover is clearly visible and retry."
        )
        return PipelineOutput(
            processing_status="no_text_detected",
            extracted_text=[],
            identified_book={
                "title": "",
                "author": "",
                "publisher": "",
                "isbn": None,
                "description": "",
                "cover_image_url": "",
            },
            predicted_subject=None,
            predicted_category=None,
            confidence_scores={
                "ocr": 0.0,
                "identification": 0.0,
                "classification": 0.0,
                "overall": 0.0,
            },
            requires_manual_verification=True,
            classifier_trained=is_model_trained(),
            quality_metrics={
                "original_shape": list(prep.original_shape),
                "processed_shape": list(prep.processed_shape),
                "blur_score": prep.blur_score,
                "brightness": prep.brightness,
                "contrast": prep.contrast,
                "is_acceptable_quality": prep.is_acceptable_quality,
                "cover_crop_applied": prep.cover_crop_applied,
                "perspective_corrected": prep.perspective_corrected,
                "applied_rotation_deg": ocr.applied_rotation_deg,
            },
            detected_text_regions_count=len(regions),
            identification_source="ocr_only",
            match_certainty="unmatched",
            warnings=warnings,
            processing_time_ms=elapsed_ms,
        )

    # Stage 4: Metadata Extraction
    extracted: ExtractedMetadata = extract_structured_metadata(ocr.lines)

    # Stage 5: External Book Identification (Google Books + Open Library)
    if enable_external_lookup:
        identified: IdentifiedBookResult = identify_book_from_metadata(
            title=extracted.title,
            author=extracted.author,
            publisher=extracted.publisher,
            isbn=extracted.isbn,
        )
    else:
        identified = IdentifiedBookResult(
            matched=False,
            certainty="unmatched",
            source="ocr_only",
            title=extracted.title,
            author=extracted.author,
            publisher=extracted.publisher,
            isbn=extracted.isbn,
            description="",
            match_score=0.0,
            requires_manual_verification=True,
        )
    warnings.extend(identified.warnings)

    # Stage 6: Scikit-learn Subject Classification
    classification: ClassificationResult = classify_book_subject(
        title=identified.title or extracted.title,
        author=identified.author or extracted.author,
        description=identified.description,
        ocr_text=ocr.raw_text,
        subject_hints=identified.subject_hints,
    )
    if not classification.classifier_ready:
        warnings.append(classification.message)

    id_conf = identified.match_score if identified.matched else max(
        extracted.confidence.get("title", 0.0),
        extracted.confidence.get("isbn", 0.0),
    )
    cls_conf = classification.confidence if classification.classifier_ready else 0.0

    # Honest overall score computed strictly from observed OCR, identification, and ML scores
    active_scores = [ocr.mean_confidence, id_conf]
    if classification.classifier_ready:
        active_scores.append(cls_conf)
    overall_conf = round(sum(active_scores) / len(active_scores), 4) if active_scores else 0.0

    requires_manual = (
        identified.requires_manual_verification
        or not classification.classifier_ready
        or ocr.mean_confidence < 0.70
        or not identified.title
    )

    processing_status = (
        "completed" if not requires_manual else "needs_manual_verification"
    )
    elapsed_ms = int((time.perf_counter() - started) * 1000)

    return PipelineOutput(
        processing_status=processing_status,
        extracted_text=ocr.raw_text,
        identified_book={
            "title": identified.title,
            "author": identified.author,
            "publisher": identified.publisher,
            "isbn": identified.isbn,
            "description": identified.description,
            "cover_image_url": identified.cover_image_url,
            "edition": extracted.edition or "",
        },
        predicted_subject=classification.predicted_subject,
        predicted_category=classification.predicted_category,
        confidence_scores={
            "ocr": round(ocr.mean_confidence, 4),
            "title_ocr": round(extracted.confidence.get("title", 0.0), 4),
            "author_ocr": round(extracted.confidence.get("author", 0.0), 4),
            "publisher_ocr": round(extracted.confidence.get("publisher", 0.0), 4),
            "isbn": round(extracted.confidence.get("isbn", 0.0), 4),
            "identification": round(id_conf, 4),
            "classification": round(cls_conf, 4),
            "overall": overall_conf,
        },
        requires_manual_verification=requires_manual,
        classifier_trained=classification.classifier_ready,
        quality_metrics={
            "original_shape": list(prep.original_shape),
            "processed_shape": list(prep.processed_shape),
            "blur_score": prep.blur_score,
            "brightness": prep.brightness,
            "contrast": prep.contrast,
            "is_acceptable_quality": prep.is_acceptable_quality,
            "cover_crop_applied": prep.cover_crop_applied,
            "perspective_corrected": prep.perspective_corrected,
            "applied_rotation_deg": ocr.applied_rotation_deg,
        },
        detected_text_regions_count=len(regions),
        identification_source=identified.source,
        match_certainty=identified.certainty,
        top_category_predictions=classification.top_predictions,
        warnings=warnings,
        processing_time_ms=elapsed_ms,
    )
