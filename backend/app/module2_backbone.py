"""Module 2 (Student 2): mock cloud backbone and journey tracking.

- /api/events is the ingest endpoint behind the mock API gateway.
- The events table plus process_new_events() stand in for a cloud event stream
  (like Kafka or Kinesis) and its consumer.
- Each session keeps a live snapshot of features that are known *at that moment*,
  so the risk model never sees the future (no data leakage).
"""
import hashlib
import json
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .db import get_db, row_to_dict
from . import service_client

router = APIRouter()

EVENT_TYPES = {
    "view_product", "add_to_cart", "remove_from_cart", "view_cart", "delivery_check",
    "payment_attempt", "purchase", "idle", "feedback",
}
SALT = "journeyguard-demo-salt"


def anonymize(customer_id: str) -> str:
    """Replace the raw customer identifier with a stable token. Raw IDs are never stored."""
    digest = hashlib.sha256((SALT + customer_id).encode("utf-8")).hexdigest()
    return "CUS-" + digest[:6].upper()


class EventIn(BaseModel):
    session_id: str
    customer_id: str
    type: str
    payload: dict = {}
    source: str = "live"


@router.post("/api/events")
def ingest(ev: EventIn):
    if ev.type not in EVENT_TYPES:
        raise HTTPException(400, f"Unknown event type {ev.type}")
    token = anonymize(ev.customer_id)
    payload = dict(ev.payload)
    payload["_source"] = ev.source
    with get_db() as db:
        cur = db.execute(
            "INSERT INTO events(session_id, customer_token, type, payload, ts) VALUES (?,?,?,?,?)",
            (ev.session_id, token, ev.type, json.dumps(payload), time.time()),
        )
    return {"event_id": cur.lastrowid, "customer_token": token, "queued": True}


@router.get("/api/sessions/{session_id}")
def get_session(session_id: str):
    with get_db() as db:
        row = db.execute("SELECT * FROM sessions WHERE session_id=?", (session_id,)).fetchone()
        if not row:
            return {"session": None, "interventions": [], "notifications": []}
        ints = db.execute("SELECT * FROM interventions WHERE session_id=? ORDER BY id", (session_id,)).fetchall()
        notes = db.execute("SELECT * FROM notifications WHERE session_id=? ORDER BY id", (session_id,)).fetchall()
    return {
        "session": row_to_dict(row),
        "interventions": [row_to_dict(r) for r in ints],
        "notifications": [row_to_dict(r) for r in notes],
    }


@router.get("/api/events/recent")
def recent_events(limit: int = 30):
    with get_db() as db:
        rows = db.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return {"events": [row_to_dict(r) for r in rows]}


def _apply(snap: dict, etype: str, payload: dict) -> None:
    """Update the session snapshot for one event."""
    if etype != "idle":
        snap["idle_minutes"] = 0.0
    if etype == "view_product":
        snap["product_views"] += 1
    elif etype == "add_to_cart":
        snap["cart_items"] += 1
    elif etype == "remove_from_cart":
        snap["cart_items"] = max(0, snap["cart_items"] - 1)
        snap["cart_removals"] += 1
        if snap["shipping_viewed"]:
            snap["removed_after_shipping"] += 1
    elif etype == "view_cart":
        snap["shipping_viewed"] = 1
    elif etype == "delivery_check":
        snap["delivery_checks"] += 1
    elif etype == "payment_attempt":
        snap["payment_attempts"] += 1
        if payload.get("status") != "success":
            snap["payment_failures"] += 1
    elif etype == "purchase":
        snap["purchased"] = 1
        snap["cart_items"] = 0
    elif etype == "idle":
        snap["idle_minutes"] += float(payload.get("minutes", 0))
    elif etype == "feedback":
        text = str(payload.get("text", ""))
        rating = int(payload.get("rating", 3))
        try:
            res = service_client.call("/mock-ml/feedback-theme", {"text": text, "rating": rating})
        except Exception:
            res = {"theme": "other", "sentiment": "negative" if rating <= 2 else "neutral"}
        snap["feedback_text"] = text[:500]
        snap["feedback_theme"] = res["theme"]
        if res["sentiment"] == "negative":
            snap["negative_feedback"] = 1


SNAPSHOT_FIELDS = [
    "product_views", "cart_items", "cart_removals", "shipping_viewed", "removed_after_shipping",
    "payment_attempts", "payment_failures", "delivery_checks", "idle_minutes", "negative_feedback",
    "feedback_text", "feedback_theme", "purchased",
]


def process_new_events(batch: int = 500) -> int:
    """Event stream consumer: read unprocessed events in order and update session snapshots."""
    with get_db() as db:
        events = db.execute(
            "SELECT * FROM events WHERE processed=0 ORDER BY id LIMIT ?", (batch,)
        ).fetchall()
    if not events:
        return 0
    for ev in events:
        payload = json.loads(ev["payload"])
        with get_db() as db:
            row = db.execute("SELECT * FROM sessions WHERE session_id=?", (ev["session_id"],)).fetchone()
            if row is None:
                db.execute(
                    "INSERT INTO sessions(session_id, customer_token, source, started, updated) VALUES (?,?,?,?,?)",
                    (ev["session_id"], ev["customer_token"], payload.get("_source", "live"), ev["ts"], ev["ts"]),
                )
                row = db.execute("SELECT * FROM sessions WHERE session_id=?", (ev["session_id"],)).fetchone()
            snap = dict(row)
        _apply(snap, ev["type"], payload)
        with get_db() as db:
            sets = ", ".join(f"{f}=?" for f in SNAPSHOT_FIELDS)
            recovered = 1 if (ev["type"] == "purchase" and db.execute(
                "SELECT 1 FROM interventions WHERE session_id=?", (ev["session_id"],)).fetchone()) else snap["recovered"]
            db.execute(
                f"UPDATE sessions SET {sets}, updated=?, dirty=1, recovered=? WHERE session_id=?",
                [snap[f] for f in SNAPSHOT_FIELDS] + [ev["ts"], recovered, ev["session_id"]],
            )
            db.execute("UPDATE events SET processed=1 WHERE id=?", (ev["id"],))
    return len(events)
