"""Train and evaluate the BookLens title/author subject classifier."""

import csv
import hashlib
import json
import unicodedata
from collections import Counter
from pathlib import Path

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import (accuracy_score, classification_report, confusion_matrix,
                             precision_recall_fscore_support)
from sklearn.model_selection import train_test_split
from sklearn.svm import LinearSVC

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "datasets" / "book_subjects.csv"
MODEL_DIR = ROOT / "models"
MINIMUM_MARGIN = 0.15  # heuristic on uncalibrated LinearSVC scores, not a probability


def load_dataset(path=DATASET):
    rows, seen = [], set()
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            cleaned = {key: unicodedata.normalize("NFC", (row.get(key) or "")).strip()
                       for key in ("title", "author", "subject", "branch", "source_url")}
            if not all(cleaned.values()):
                raise ValueError(f"Dataset row has missing required metadata: {row!r}")
            key = (cleaned["title"].casefold(), cleaned["author"].casefold())
            if key not in seen:
                rows.append(cleaned)
                seen.add(key)
    counts = Counter(row["subject"] for row in rows)
    if len(counts) < 2 or min(counts.values(), default=0) < 2:
        raise ValueError("Need at least two genuine book records per subject for stratified evaluation")
    return rows


def train_and_evaluate(dataset_path=DATASET, output_dir=MODEL_DIR):
    rows = load_dataset(dataset_path)
    texts = np.array([f"{row['title']} {row['author']}" for row in rows])
    labels = np.array([row["subject"] for row in rows])
    branches = {}
    for row in rows:
        old = branches.setdefault(row["subject"], row["branch"])
        if old != row["branch"]:
            raise ValueError(f"Subject maps to multiple branches: {row['subject']}")

    # Split raw records first. The held-out titles/authors do not influence IDF.
    train_x, test_x, train_y, test_y = train_test_split(
        texts, labels, test_size=0.34, random_state=42, stratify=labels)
    eval_vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True,
                                      strip_accents="unicode", lowercase=True)
    train_matrix = eval_vectorizer.fit_transform(train_x)
    test_matrix = eval_vectorizer.transform(test_x)
    eval_classifier = LinearSVC(class_weight="balanced", random_state=42)
    eval_classifier.fit(train_matrix, train_y)
    classes = sorted(set(labels))
    predicted = eval_classifier.predict(test_matrix)
    report = classification_report(test_y, predicted, labels=classes, output_dict=True,
                                   zero_division=0)
    accuracy = accuracy_score(test_y, predicted)
    p, r, f, _ = precision_recall_fscore_support(test_y, predicted, average="macro", zero_division=0)
    matrix = confusion_matrix(test_y, predicted, labels=classes)
    digest = hashlib.sha256(Path(dataset_path).read_bytes()).hexdigest()

    # Refit a deployment bundle on all available genuine records only after evaluation.
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True,
                                 strip_accents="unicode", lowercase=True)
    full_matrix = vectorizer.fit_transform(texts)
    classifier = LinearSVC(class_weight="balanced", random_state=42).fit(full_matrix, labels)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump({"vectorizer": vectorizer, "classifier": classifier,
                 "subject_to_branch": branches, "minimum_margin": MINIMUM_MARGIN,
                 "dataset_size": len(rows), "dataset_sha256": digest,
                 "classes": classes}, output_dir / "subject_classifier.joblib")
    metrics = {"dataset_size": len(rows), "train_size": len(train_x), "test_size": len(test_x),
               "classes": classes, "accuracy": accuracy, "precision_macro": p,
               "recall_macro": r, "f1_macro": f,
               "precision_weighted": precision_recall_fscore_support(test_y, predicted, average="weighted", zero_division=0)[0],
               "recall_weighted": precision_recall_fscore_support(test_y, predicted, average="weighted", zero_division=0)[1],
               "f1_weighted": precision_recall_fscore_support(test_y, predicted, average="weighted", zero_division=0)[2],
               "classification_report": report, "dataset_sha256": digest,
               "limitation": "Small seed dataset; held-out test has approximately one record per class. Metrics are highly uncertain and are not evidence of production accuracy."}
    (output_dir / "evaluation.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    with (output_dir / "confusion_matrix.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["actual\\predicted", *classes])
        writer.writerows([[label, *values] for label, values in zip(classes, matrix.tolist())])
    print(f"Dataset: {len(rows)} genuine records; train: {len(train_x)}; test: {len(test_x)}")
    print(f"Accuracy {accuracy:.3f} | macro precision {p:.3f} | macro recall {r:.3f} | macro F1 {f:.3f}")
    print("Confusion matrix (rows=actual, columns=predicted):")
    print(matrix)
    print(metrics["limitation"])
    return metrics


if __name__ == "__main__":
    train_and_evaluate()
