"""Load the trained book subject model and provide cautious suggestions."""

from functools import lru_cache
from pathlib import Path

import joblib

MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "subject_classifier.joblib"


@lru_cache(maxsize=1)
def _load_model():
    if not MODEL_PATH.is_file():
        return None
    try:
        return joblib.load(MODEL_PATH)
    except Exception:
        return None


def predict_subject(title="", author=""):
    """Return a suggestion only when the linear decision margin clears a heuristic.

    LinearSVC margins are uncalibrated scores, never probabilities. Every result
    remains a suggestion that an administrator must verify before saving.
    """
    model = _load_model()
    text = " ".join(part.strip() for part in (str(title or ""), str(author or "")) if part.strip())
    if model is None or not text:
        return {"status": "insufficient", "predicted_subject": None, "predicted_branch": None,
                "score_margin": None, "needs_manual_selection": True, "requires_admin_review": True}
    scores = model["classifier"].decision_function(model["vectorizer"].transform([text]))[0]
    ranked = sorted(((float(score), label) for score, label in zip(scores, model["classifier"].classes_)), reverse=True)
    margin = ranked[0][0] - ranked[1][0] if len(ranked) > 1 else float("inf")
    threshold = float(model.get("minimum_margin", 0.15))
    if margin < threshold:
        return {"status": "insufficient", "predicted_subject": None, "predicted_branch": None,
                "score_margin": round(margin, 4), "needs_manual_selection": True, "requires_admin_review": True}
    subject = ranked[0][1]
    return {"status": "suggested", "predicted_subject": subject,
            "predicted_branch": model["subject_to_branch"].get(subject),
            "score_margin": round(margin, 4), "needs_manual_selection": False,
            "requires_admin_review": True}
