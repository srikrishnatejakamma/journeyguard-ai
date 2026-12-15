"""Unit tests for anonymization, friction rules, the risk model and the mock services."""
from app.module2_backbone import anonymize
from app.module3_ml import FEATURES, generate_sessions, risk_level
from app.module4_recovery import detect_frictions

BASE = {f: 0 for f in FEATURES} | {"feedback_text": "", "feedback_theme": None}


def test_anonymize_is_stable_and_hides_raw_id():
    a, b = anonymize("asha@example.com"), anonymize("asha@example.com")
    assert a == b and a.startswith("CUS-") and "asha" not in a
    assert anonymize("rahul@example.com") != a


def test_friction_rules_each_category():
    assert detect_frictions(BASE) == []
    assert detect_frictions(BASE | {"payment_failures": 2})[0]["type"] == "payment"
    assert detect_frictions(BASE | {"delivery_checks": 3})[0]["type"] == "delivery"
    assert detect_frictions(BASE | {"removed_after_shipping": 1})[0]["type"] == "price"
    assert detect_frictions(BASE | {"negative_feedback": 1, "feedback_theme": "delivery"})[0]["type"] == "support"
    assert detect_frictions(BASE | {"product_views": 9})[0]["type"] == "product"


def test_one_delivery_check_is_not_friction():
    assert detect_frictions(BASE | {"delivery_checks": 1}) == []


def test_frictions_sorted_strongest_first():
    out = detect_frictions(BASE | {"payment_failures": 2, "delivery_checks": 2})
    assert [f["type"] for f in out] == ["payment", "delivery"]


def test_risk_levels_match_thresholds():
    assert risk_level(0.29) == "low"
    assert risk_level(0.30) == "medium"
    assert risk_level(0.70) == "medium"
    assert risk_level(0.71) == "high"


def test_synthetic_data_is_reproducible_and_labelled():
    a, b = generate_sessions(500, seed=1), generate_sessions(500, seed=1)
    assert a.equals(b)
    assert set(a["abandoned"].unique()) <= {0, 1}
    assert set(FEATURES) <= set(a.columns)


def test_predict_ranks_risky_session_above_calm_one(client):
    calm = client.post("/mock-ml/predict", json={"product_views": 3, "cart_items": 2}).json()
    risky = client.post("/mock-ml/predict", json={"payment_failures": 2, "idle_minutes": 20, "cart_items": 1}).json()
    assert risky["risk"] > calm["risk"]
    assert risky["level"] == "high"
    assert risky["drivers"][0]["feature"] in {"failed payments", "idle minutes"}


def test_model_metrics_are_labelled_synthetic(client):
    m = client.get("/mock-ml/metrics").json()
    assert m["roc_auc"] > 0.7
    assert "synthetic" in m["note"]


def test_feedback_theme_classifier(client):
    r = client.post("/mock-ml/feedback-theme", json={"text": "Delivery was late and the courier never came", "rating": 1}).json()
    assert r == {"theme": "delivery", "sentiment": "negative"}
    r = client.post("/mock-ml/feedback-theme", json={"text": "Love it", "rating": 5}).json()
    assert r["sentiment"] == "positive"


def test_mock_payment_force_and_config(client):
    assert client.post("/mock-pay/charge", json={"session_id": "x", "amount": 10, "force": "fail"}).json()["status"] == "failed"
    assert client.post("/mock-pay/charge", json={"session_id": "x", "amount": 10, "force": "success"}).json()["status"] == "success"
    client.post("/mock-pay/config", json={"failure_rate": 1.0})
    assert client.post("/mock-pay/charge", json={"session_id": "x", "amount": 10}).json()["status"] == "failed"
    client.post("/mock-pay/config", json={"failure_rate": 0.2})


def test_whatif_matches_rules_and_model(client):
    r = client.post("/api/whatif", json={"payment_failures": 2, "idle_minutes": 20, "cart_items": 1}).json()
    assert r["frictions"][0]["type"] == "payment"
    assert r["owner"] == "Operations"
    assert r["would_intervene"] is True
    calm = client.post("/api/whatif", json={"product_views": 2, "cart_items": 1}).json()
    assert calm["frictions"] == [] and calm["would_intervene"] is False


def test_unknown_event_type_rejected(client):
    r = client.post("/api/events", json={"session_id": "s", "customer_id": "c", "type": "hack", "payload": {}})
    assert r.status_code == 400
