"""Test setup: isolated database and model folder, and service-to-service calls routed in-process."""
import pytest
from fastapi.testclient import TestClient

from app import db, module3_ml, service_client
from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(module3_ml, "MODEL_PATH", tmp_path / "model.pkl")
    monkeypatch.setattr(module3_ml, "METRICS_PATH", tmp_path / "metrics.json")
    monkeypatch.setattr(module3_ml, "DATA_PATH", tmp_path / "sessions.csv")
    monkeypatch.setattr(module3_ml, "_model", None)
    db.init_db()
    module3_ml.ensure_model()

    c = TestClient(app)  # no "with": the background worker thread is not started

    def in_process_call(path, body, timeout=10.0):
        r = c.post(path, json=body)
        r.raise_for_status()
        return r.json()

    monkeypatch.setattr(service_client, "call", in_process_call)
    return c


def send(client, session_id, etype, payload=None, customer="tester@example.com"):
    r = client.post("/api/events", json={"session_id": session_id, "customer_id": customer, "type": etype, "payload": payload or {}})
    assert r.status_code == 200, r.text
    return r.json()
