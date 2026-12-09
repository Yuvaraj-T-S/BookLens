"""Train the SmartLib AI academic subject classifier (TF-IDF + Logistic Regression)."""

from datetime import datetime, timezone
import json
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.pipeline import Pipeline

from ml.classification import (
    DEFAULT_MODEL_PATH,
    MODELS_DIR,
    TARGET_CATEGORIES,
    load_training_corpus,
)


def train_subject_classifier(model_path: Path = DEFAULT_MODEL_PATH) -> dict:
    texts, labels = load_training_corpus()
    if len(texts) < 20:
        raise RuntimeError(
            f"Not enough training samples ({len(texts)}) to train subject classifier."
        )

    pipeline = Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    ngram_range=(1, 2),
                    stop_words="english",
                    sublinear_tf=True,
                    min_df=1,
                    max_features=8000,
                ),
            ),
            (
                "clf",
                LogisticRegression(
                    max_iter=1500,
                    C=12.0,
                    class_weight="balanced",
                    random_state=42,
                ),
            ),
        ]
    )

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_scores = cross_val_score(pipeline, texts, labels, cv=cv, scoring="accuracy")

    pipeline.fit(texts, labels)

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    metadata = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "sample_count": len(texts),
        "classes": list(pipeline.classes_),
        "target_categories": TARGET_CATEGORIES,
        "cv_accuracy_mean": round(float(cv_scores.mean()), 4),
        "cv_accuracy_std": round(float(cv_scores.std()), 4),
    }
    joblib.dump({"pipeline": pipeline, "metadata": metadata}, model_path)

    metrics_path = MODELS_DIR / "training_metrics.json"
    metrics_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


if __name__ == "__main__":
    summary = train_subject_classifier()
    print("Trained SmartLib AI subject classifier:")
    print(json.dumps(summary, indent=2))
