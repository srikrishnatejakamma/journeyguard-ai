"""End-to-end: events -> event stream worker -> risk + rules -> mock LLM -> recovery -> notifications -> dashboard."""
import random
import sqlite3

from app import db
from app.module2_backbone import process_new_events
from app.module4_recovery import run_recovery
from app.module5_dashboard import simulate_customer_responses
from tests.conftest import send


def tick():
    process_new_events()
    run_recovery()


def journey(client, sid, steps):
    for etype, payload in steps:
        send(client, sid, etype, payload)
    tick()
    return client.get(f"/api/sessions/{sid}").json()


PAYMENT = [("view_product", {"product_id": "P2"}), ("add_to_cart", {}), ("view_cart", {}),
           ("payment_attempt", {"status": "failed"}), ("payment_attempt", {"status": "failed"}), ("idle", {"minutes": 20})]


def test_payment_trouble_triggers_recovery(client):
    d = journey(client, "S-PAY", PAYMENT)
    s = d["session"]
    assert s["risk_level"] == "high" and s["primary_friction"] == "payment"
    assert s["customer_token"].startswith("CUS-")
    [i] = d["interventions"]
    assert i["owner_team"] == "Operations"
    assert "payment" in i["cause"].lower()
    channels = sorted(n["channel"] for n in d["notifications"])
    assert channels == ["in-app", "team-queue"]


def test_raw_customer_id_never_stored(client):
    journey(client, "S-PII", PAYMENT)
    conn = sqlite3.connect(db.DB_PATH)
    for table in ("events", "sessions", "interventions", "notifications"):
        dump = " ".join(str(v) for row in conn.execute(f"SELECT * FROM {table}") for v in row)
        assert "tester@example.com" not in dump, table


def test_intervention_not_repeated(client):
    journey(client, "S-REP", PAYMENT)
    d = journey(client, "S-REP", [("idle", {"minutes": 5})])
    assert len(d["interventions"]) == 1


def test_unhappy_customer_gets_agent_ticket(client):
    d = journey(client, "S-SAD", [("view_product", {}), ("add_to_cart", {}),
                                  ("feedback", {"rating": 1, "text": "Delivery was late and support never replied"}), ("idle", {"minutes": 10})])
    assert d["session"]["primary_friction"] == "support"
    assert d["interventions"][0]["assisted_reply"]
    assert "agent-ticket" in {n["channel"] for n in d["notifications"]}


def test_happy_buyer_no_intervention(client):
    d = journey(client, "S-OK", [("view_product", {}), ("add_to_cart", {}), ("view_cart", {}),
                                 ("payment_attempt", {"status": "success"}), ("purchase", {})])
    assert d["session"]["risk_level"] == "purchased"
    assert d["interventions"] == [] and d["notifications"] == []


def test_purchase_after_intervention_counts_as_recovered(client):
    journey(client, "S-REC", PAYMENT)
    d = journey(client, "S-REC", [("payment_attempt", {"status": "success"}), ("purchase", {})])
    assert d["session"]["recovered"] == 1
    summary = client.get("/api/dashboard/summary").json()
    assert summary["recovered"] == 1 and summary["intervened"] == 1


def test_seed_and_simulated_responses(client, monkeypatch):
    import app.module5_dashboard as m5
    client.post("/api/demo/seed?count=40")
    tick()
    summary = client.get("/api/dashboard/summary").json()
    assert summary["sessions"] == 40 and summary["intervened"] > 0
    monkeypatch.setattr(m5, "RESPONSE_DELAY_SECONDS", -1)
    monkeypatch.setattr(m5, "RESPONSE_PROBABILITY", {k: 1.0 for k in m5.RESPONSE_PROBABILITY})
    bought = simulate_customer_responses(random.Random(0))
    tick()
    assert bought == summary["intervened"]
    assert client.get("/api/dashboard/summary").json()["recovered"] == bought
    assert simulate_customer_responses(random.Random(0)) == 0  # each session decided only once


def test_reset_clears_everything(client):
    journey(client, "S-X", PAYMENT)
    client.post("/api/demo/reset")
    assert client.get("/api/dashboard/summary").json()["sessions"] == 0


def test_health_lists_every_mock_service(client):
    journey(client, "S-H", PAYMENT)
    names = {s["service"] for s in client.get("/api/health").json()["services"]}
    assert {"Mock ML endpoint", "Mock LLM service", "Mock notification service", "Mock payment gateway"} <= names
