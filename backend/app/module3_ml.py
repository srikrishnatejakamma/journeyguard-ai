"""Module 3 (Student 3): synthetic data and abandonment risk prediction.

- mock_bucket/ stands in for cloud object storage: dataset, model file and metrics live there.
- /mock-ml/predict stands in for a cloud model endpoint.
- /mock-ml/feedback-theme is a keyword-based feedback theme classifier.

All data is synthetic. Model metrics describe performance on synthetic data only.
"""
import json

import joblib
import numpy as np
import pandas as pd
from fastapi import APIRouter
from pydantic import BaseModel
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import config

router = APIRouter()

FEATURES = [
    "product_views", "cart_items", "removed_after_shipping", "payment_failures",
    "delivery_checks", "idle_minutes", "negative_feedback",
]
FEATURE_LABELS = {
    "product_views": "product page views",
    "cart_items": "items in cart",
    "removed_after_shipping": "items removed after seeing shipping",
    "payment_failures": "failed payments",
    "delivery_checks": "delivery date checks",
    "idle_minutes": "idle minutes",
    "negative_feedback": "negative feedback",
}
MODEL_PATH = config.MOCK_BUCKET / "model.pkl"
METRICS_PATH = config.MOCK_BUCKET / "metrics.json"
DATA_PATH = config.MOCK_BUCKET / "synthetic_sessions.csv"

_model = None


def generate_sessions(n: int = 5000, seed: int = 42) -> pd.DataFrame:
    """Synthetic session snapshots with an abandonment label. Features are what is known at prediction time."""
    rng = np.random.default_rng(seed)
    views = rng.poisson(5, n) + 1
    cart = rng.binomial(4, 0.35, n)
    failures = np.where(rng.random(n) < 0.8, 0, rng.integers(1, 4, n))
    delivery = rng.poisson(0.7, n)
    removed = ((rng.random(n) < 0.15) & (cart > 0)).astype(int)
    idle = np.round(rng.exponential(5, n), 1)
    negative = (rng.random(n) < 0.08).astype(int)
    logit = (
        -2.2 + 0.05 * views - 0.3 * np.minimum(cart, 3) + 1.4 * failures + 0.6 * delivery
        + 1.8 * removed + 0.12 * idle + 1.5 * negative + rng.normal(0, 0.8, n)
    )
    abandoned = (rng.random(n) < 1 / (1 + np.exp(-logit))).astype(int)
    df = pd.DataFrame({
        "session_id": [f"S{i:05d}" for i in range(1, n + 1)],
        "product_views": views, "cart_items": cart, "removed_after_shipping": removed,
        "payment_failures": failures, "delivery_checks": delivery, "idle_minutes": idle,
        "negative_feedback": negative, "abandoned": abandoned,
    })
    return df


def train_and_save() -> dict:
    df = generate_sessions()
    df.to_csv(DATA_PATH, index=False)
    X, y = df[FEATURES], df["abandoned"]
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.25, random_state=7, stratify=y)
    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    model.fit(X_tr, y_tr)
    prob = model.predict_proba(X_te)[:, 1]
    pred = (prob >= 0.5).astype(int)
    metrics = {
        "model": "Logistic Regression",
        "trained_on": "synthetic sessions",
        "rows": int(len(df)),
        "abandonment_rate": round(float(y.mean()), 3),
        "precision": round(float(precision_score(y_te, pred)), 3),
        "recall": round(float(recall_score(y_te, pred)), 3),
        "f1": round(float(f1_score(y_te, pred)), 3),
        "roc_auc": round(float(roc_auc_score(y_te, prob)), 3),
        "accuracy": round(float(accuracy_score(y_te, pred)), 3),
        "note": "Measured on synthetic data only. Not evidence of real-world performance.",
    }
    joblib.dump(model, MODEL_PATH)
    METRICS_PATH.write_text(json.dumps(metrics, indent=2))
    return metrics


def ensure_model():
    global _model
    if not MODEL_PATH.exists():
        train_and_save()
    _model = joblib.load(MODEL_PATH)
    return _model


def risk_level(p: float) -> str:
    if p > config.HIGH_RISK:
        return "high"
    if p >= config.MEDIUM_RISK:
        return "medium"
    return "low"


class Snapshot(BaseModel):
    product_views: float = 0
    cart_items: float = 0
    removed_after_shipping: float = 0
    payment_failures: float = 0
    delivery_checks: float = 0
    idle_minutes: float = 0
    negative_feedback: float = 0


@router.post("/mock-ml/predict")
def predict(s: Snapshot):
    model = _model or ensure_model()
    x = pd.DataFrame([[getattr(s, f) for f in FEATURES]], columns=FEATURES)
    p = float(model.predict_proba(x)[0, 1])
    # Simple explanation: contribution of each feature on the scaled scale (coefficient x scaled value)
    scaler, lr = model.named_steps["standardscaler"], model.named_steps["logisticregression"]
    contrib = (scaler.transform(x)[0]) * lr.coef_[0]
    drivers = sorted(
        [{"feature": FEATURE_LABELS[f], "impact": round(float(c), 2)} for f, c in zip(FEATURES, contrib) if c > 0.05],
        key=lambda d: -d["impact"],
    )[:3]
    return {"risk": round(p, 3), "level": risk_level(p), "drivers": drivers, "model": "logistic_regression", "mock_endpoint": True}


@router.get("/mock-ml/metrics")
def metrics():
    if not METRICS_PATH.exists():
        ensure_model()
    return json.loads(METRICS_PATH.read_text())


@router.post("/mock-ml/retrain")
def retrain():
    global _model
    m = train_and_save()
    _model = joblib.load(MODEL_PATH)
    return m


THEMES = {
    "delivery": ["late", "delivery", "delay", "shipping time", "arrive", "courier", "not delivered"],
    "price": ["expensive", "price", "costly", "shipping charge", "fee", "overpriced"],
    "payment": ["payment", "card", "upi", "declined", "otp", "charged", "refund"],
    "product": ["quality", "broken", "size", "description", "fake", "damaged"],
    "support": ["support", "no response", "rude", "agent", "help"],
}
NEGATIVE_WORDS = ["bad", "worst", "late", "angry", "broken", "never", "not", "poor", "declined", "terrible", "disappointed", "expensive"]


class FeedbackIn(BaseModel):
    text: str
    rating: int = 3


@router.post("/mock-ml/feedback-theme")
def feedback_theme(fb: FeedbackIn):
    t = fb.text.lower()
    scores = {k: sum(w in t for w in words) for k, words in THEMES.items()}
    theme = max(scores, key=scores.get) if max(scores.values()) > 0 else "other"
    neg_hits = sum(w in t for w in NEGATIVE_WORDS)
    sentiment = "negative" if fb.rating <= 2 or neg_hits >= 2 else ("positive" if fb.rating >= 4 else "neutral")
    return {"theme": theme, "sentiment": sentiment}
