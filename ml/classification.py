"""Stage 6: Scikit-learn academic subject classifier & operator correction logging."""

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import joblib

ML_DIR = Path(__file__).resolve().parent
MODELS_DIR = ML_DIR / "models"
DATASETS_DIR = ML_DIR / "datasets"
DEFAULT_MODEL_PATH = MODELS_DIR / "subject_classifier.joblib"
CORRECTIONS_PATH = DATASETS_DIR / "operator_corrections.jsonl"

TARGET_CATEGORIES = [
    "Computer Science",
    "Mathematics",
    "Physics",
    "Chemistry",
    "Electronics",
    "Mechanical Engineering",
    "Civil Engineering",
    "Electrical Engineering",
    "Data Science and AI",
    "Other",
]


@dataclass
class ClassificationResult:
    classifier_ready: bool
    predicted_category: Optional[str]
    predicted_subject: Optional[str]
    confidence: float
    top_predictions: List[Dict[str, float | str]]
    message: str


def is_model_trained(model_path: Path = DEFAULT_MODEL_PATH) -> bool:
    return model_path.exists() and model_path.is_file()


def _infer_subject_label(text: str, category: str, subject_hints: List[str]) -> str:
    if subject_hints:
        return subject_hints[0]
    lower = text.lower()
    subject_keywords = [
        ("algorithm", "Algorithms & Data Structures"),
        ("compiler", "Compiler Design"),
        ("operating system", "Operating Systems"),
        ("database", "Database Systems"),
        ("network", "Computer Networks"),
        ("linear algebra", "Linear Algebra"),
        ("calculus", "Calculus & Analysis"),
        ("discrete", "Discrete Mathematics"),
        ("quantum", "Quantum Mechanics"),
        ("electrodynamics", "Electromagnetism"),
        ("thermodynamics", "Thermodynamics"),
        ("organic", "Organic Chemistry"),
        ("vlsi", "VLSI & Integrated Circuits"),
        ("signal processing", "Digital Signal Processing"),
        ("fluid", "Fluid Mechanics"),
        ("structural", "Structural Analysis"),
        ("geotechnical", "Geotechnical Engineering"),
        ("control", "Control Systems"),
        ("power", "Power Systems"),
        ("machine learning", "Machine Learning"),
        ("deep learning", "Deep Neural Networks"),
        ("natural language", "Natural Language Processing"),
    ]
    for kw, label in subject_keywords:
        if kw in lower:
            return label
    return category


def classify_book_subject(
    *,
    title: str,
    author: str = "",
    description: str = "",
    ocr_text: Optional[List[str]] = None,
    subject_hints: Optional[List[str]] = None,
    model_path: Path = DEFAULT_MODEL_PATH,
) -> ClassificationResult:
    """
    Predict academic discipline using the trained Scikit-learn TF-IDF classifier.
    If the model artifact is not trained yet, honestly report classifier_ready=False.
    """
    if not is_model_trained(model_path):
        return ClassificationResult(
            classifier_ready=False,
            predicted_category=None,
            predicted_subject=None,
            confidence=0.0,
            top_predictions=[],
            message=(
                "Subject classification model is not trained yet. "
                "Run `python -m ml.train_model` to train and evaluate the classifier."
            ),
        )

    combined_parts = [
        title.strip(),
        title.strip(),  # upweight title signal naturally
        author.strip(),
        description.strip(),
        " ".join(subject_hints or []),
        " ".join(ocr_text or []),
    ]
    combined_text = " ".join(part for part in combined_parts if part).strip()

    if not combined_text:
        return ClassificationResult(
            classifier_ready=True,
            predicted_category=None,
            predicted_subject=None,
            confidence=0.0,
            top_predictions=[],
            message="Insufficient text available for subject classification.",
        )

    artifact = joblib.load(model_path)
    pipeline = artifact["pipeline"]
    classes = list(pipeline.classes_)
    probs = pipeline.predict_proba([combined_text])[0]

    ranked = sorted(
        zip(classes, probs),
        key=lambda pair: float(pair[1]),
        reverse=True,
    )
    best_cat, best_prob = ranked[0]
    top_predictions = [
        {"category": str(cat), "confidence": round(float(prob), 4)}
        for cat, prob in ranked[:3]
    ]

    subject_label = _infer_subject_label(
        combined_text, str(best_cat), subject_hints or []
    )

    return ClassificationResult(
        classifier_ready=True,
        predicted_category=str(best_cat),
        predicted_subject=subject_label,
        confidence=round(float(best_prob), 4),
        top_predictions=top_predictions,
        message="Subject classified using trained TF-IDF + LogisticRegression model.",
    )


def save_operator_correction(
    *,
    title: str,
    author: str,
    description: str,
    ocr_text: List[str],
    predicted_category: Optional[str],
    corrected_category: str,
) -> Path:
    """Persist operator-corrected subject label as future supervised training data."""
    DATASETS_DIR.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "title": title.strip(),
        "author": author.strip(),
        "description": description.strip(),
        "ocr_text": ocr_text,
        "predicted_category": predicted_category,
        "corrected_category": corrected_category.strip(),
    }
    with CORRECTIONS_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return CORRECTIONS_PATH


def load_training_corpus() -> Tuple[List[str], List[str]]:
    """Load base academic dataset plus any operator-verified corrections."""
    import csv

    texts: List[str] = []
    labels: List[str] = []

    base_csv = DATASETS_DIR / "academic_books_train.csv"
    if base_csv.exists():
        with base_csv.open("r", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                title = (row.get("title") or "").strip()
                body = (row.get("text") or "").strip()
                cat = (row.get("category") or "").strip()
                if title and cat:
                    texts.append(f"{title} {title} {body}".strip())
                    labels.append(cat)

    if CORRECTIONS_PATH.exists():
        with CORRECTIONS_PATH.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    continue
                cat = (item.get("corrected_category") or "").strip()
                title = (item.get("title") or "").strip()
                if title and cat in TARGET_CATEGORIES:
                    combined = " ".join(
                        [
                            title,
                            title,
                            item.get("author", ""),
                            item.get("description", ""),
                            " ".join(item.get("ocr_text") or []),
                        ]
                    ).strip()
                    texts.append(combined)
                    labels.append(cat)

    return texts, labels
