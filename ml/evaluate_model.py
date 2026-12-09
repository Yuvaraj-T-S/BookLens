"""Evaluate the SmartLib AI academic subject classifier with stratified split & CV."""

import json
from sklearn.metrics import accuracy_score, classification_report
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from ml.classification import load_training_corpus


def evaluate_subject_classifier() -> dict:
    texts, labels = load_training_corpus()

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

    # 5-fold out-of-fold predictions across the full corpus
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    oof_preds = cross_val_predict(pipeline, texts, labels, cv=cv)
    cv_accuracy = accuracy_score(labels, oof_preds)
    report = classification_report(labels, oof_preds, output_dict=True, zero_division=0)

    # Stratified 80/20 holdout evaluation
    x_train, x_test, y_train, y_test = train_test_split(
        texts, labels, test_size=0.2, random_state=42, stratify=labels
    )
    pipeline.fit(x_train, y_train)
    holdout_preds = pipeline.predict(x_test)
    holdout_accuracy = accuracy_score(y_test, holdout_preds)

    return {
        "total_samples": len(texts),
        "cv_5fold_accuracy": round(float(cv_accuracy), 4),
        "holdout_20pct_accuracy": round(float(holdout_accuracy), 4),
        "macro_f1": round(float(report["macro avg"]["f1-score"]), 4),
        "weighted_f1": round(float(report["weighted avg"]["f1-score"]), 4),
        "per_class_report": classification_report(labels, oof_preds, zero_division=0),
    }


if __name__ == "__main__":
    results = evaluate_subject_classifier()
    print(f"Samples: {results['total_samples']}")
    print(f"5-Fold CV Accuracy: {results['cv_5fold_accuracy']:.4f}")
    print(f"Holdout (20%) Accuracy: {results['holdout_20pct_accuracy']:.4f}")
    print(f"Macro F1: {results['macro_f1']:.4f}")
    print("\nPer-Class 5-Fold Report:\n" + results["per_class_report"])
    print(json.dumps({k: v for k, v in results.items() if k != "per_class_report"}, indent=2))
