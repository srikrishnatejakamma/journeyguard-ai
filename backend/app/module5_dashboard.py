"""Module 5 (Student 5): dashboard read APIs, service health (mock monitoring) and demo tools."""
import json
import random
import time
import uuid

from fastapi import APIRouter

from .db import get_db, reset_db, row_to_dict
from .module2_backbone import ingest, EventIn

router = APIRouter()


@router.get("/api/dashboard/summary")
def summary():
    with get_db() as db:
        q = lambda sql: db.execute(sql).fetchone()[0]
        sessions = q("SELECT COUNT(*) FROM sessions")
        high = q("SELECT COUNT(*) FROM sessions WHERE risk_level='high'")
        with_cart = q("SELECT COUNT(*) FROM sessions WHERE cart_items>0 OR purchased=1 OR cart_removals>0")
        not_bought = q("SELECT COUNT(*) FROM sessions WHERE (cart_items>0 OR cart_removals>0) AND purchased=0")
        recovered = q("SELECT COUNT(*) FROM sessions WHERE recovered=1")
        intervened = q("SELECT COUNT(DISTINCT session_id) FROM interventions")
        frictions = db.execute(
            "SELECT friction, COUNT(*) n FROM interventions GROUP BY friction ORDER BY n DESC").fetchall()
        teams = db.execute(
            "SELECT owner_team, COUNT(*) n FROM interventions GROUP BY owner_team ORDER BY n DESC").fetchall()
    return {
        "sessions": sessions,
        "high_risk": high,
        "cart_abandonment_rate": round(not_bought / with_cart, 3) if with_cart else 0,
        "intervened": intervened,
        "recovered": recovered,
        "recovery_rate": round(recovered / intervened, 3) if intervened else 0,
        "frictions": [dict(r) for r in frictions],
        "teams": [dict(r) for r in teams],
        "note": "Simulated data from the local demo, not real results.",
    }


@router.get("/api/dashboard/interventions")
def interventions(team: str | None = None, limit: int = 100):
    q = """SELECT i.*, s.purchased, s.risk AS current_risk, s.risk_level FROM interventions i
           JOIN sessions s ON s.session_id=i.session_id"""
    args = []
    if team:
        q += " WHERE i.owner_team=?"
        args.append(team)
    q += " ORDER BY i.risk DESC, i.id DESC LIMIT ?"
    args.append(limit)
    with get_db() as db:
        rows = db.execute(q, args).fetchall()
    return {"interventions": [row_to_dict(r) for r in rows]}


@router.get("/api/dashboard/sessions")
def sessions(limit: int = 100):
    with get_db() as db:
        rows = db.execute("SELECT * FROM sessions ORDER BY updated DESC LIMIT ?", (limit,)).fetchall()
    return {"sessions": [row_to_dict(r) for r in rows]}


SERVICE_NAMES = {
    "/api/events": "API gateway: events",
    "/mock-pay": "Mock payment gateway",
    "/mock-ml": "Mock ML endpoint",
    "/mock-llm": "Mock LLM service",
    "/mock-notify": "Mock notification service",
}


def service_for(path: str) -> str | None:
    for prefix, name in SERVICE_NAMES.items():
        if path.startswith(prefix):
            return name
    return None


@router.get("/api/health")
def health():
    since = time.time() - 600
    with get_db() as db:
        rows = db.execute(
            """SELECT service, COUNT(*) calls, AVG(ms) avg_ms, MAX(ms) max_ms,
               SUM(CASE WHEN status>=400 THEN 1 ELSE 0 END) errors, MAX(ts) last
               FROM request_log WHERE ts>? GROUP BY service ORDER BY service""", (since,)).fetchall()
        recent = db.execute("SELECT * FROM request_log ORDER BY id DESC LIMIT 25").fetchall()
        backlog = db.execute("SELECT COUNT(*) FROM events WHERE processed=0").fetchone()[0]
    services = {r["service"]: dict(r) for r in rows}
    out = []
    for name in SERVICE_NAMES.values():
        r = services.get(name, {"calls": 0, "avg_ms": 0, "max_ms": 0, "errors": 0, "last": None})
        out.append({"service": name, "status": "degraded" if r["errors"] else "up",
                    "calls": r["calls"], "avg_ms": round(r["avg_ms"] or 0, 1), "max_ms": round(r["max_ms"] or 0, 1),
                    "errors": r["errors"], "last": r["last"]})
    out.append({"service": "Event stream worker", "status": "up", "calls": None, "avg_ms": None,
                "max_ms": None, "errors": 0, "last": None, "backlog": backlog})
    return {"services": out, "recent": [dict(r) for r in recent], "window": "last 10 minutes"}


# ---------------- Demo tools ----------------

@router.post("/api/demo/reset")
def demo_reset():
    reset_db()
    return {"reset": True}


def _journey(rng: random.Random) -> list[tuple[str, dict]]:
    """A random background shopper journey."""
    steps = [("view_product", {"product_id": f"P{rng.randint(1, 6)}"}) for _ in range(rng.randint(1, 9))]
    kind = rng.choices(["buyer", "payment", "delivery", "price", "unhappy", "browser"], [35, 18, 14, 14, 7, 12])[0]
    if kind == "browser":
        return steps + [("idle", {"minutes": rng.randint(5, 25)})]
    steps += [("add_to_cart", {"product_id": f"P{rng.randint(1, 6)}"}) for _ in range(rng.randint(1, 3))]
    steps.append(("view_cart", {}))
    if kind == "delivery":
        steps += [("delivery_check", {})] * rng.randint(2, 4) + [("idle", {"minutes": rng.randint(5, 20)})]
    elif kind == "price":
        steps += [("remove_from_cart", {})] * rng.randint(1, 2) + [("idle", {"minutes": rng.randint(5, 20)})]
    elif kind == "payment":
        steps += [("payment_attempt", {"status": "failed"})] * rng.randint(1, 3) + [("idle", {"minutes": rng.randint(5, 25)})]
    elif kind == "unhappy":
        steps += [("feedback", {"rating": 1, "text": rng.choice([
            "Delivery was late last time and support never replied", "Too expensive, shipping charge is a bad surprise",
            "Payment declined twice, terrible experience"])}), ("idle", {"minutes": 10})]
    if kind == "buyer" or rng.random() < 0.25:
        steps += [("payment_attempt", {"status": "success"}), ("purchase", {})]
    return steps


# Chance that a simulated background shopper comes back and buys after a recovery nudge.
# These are made-up demo assumptions, not measured response rates.
RESPONSE_PROBABILITY = {"payment": 0.45, "delivery": 0.40, "price": 0.35, "product": 0.25, "support": 0.15}
RESPONSE_DELAY_SECONDS = 4


def simulate_customer_responses(rng: random.Random | None = None) -> int:
    """Background (seeded) shoppers who received a recovery message sometimes come back and buy.
    Live sessions from the storefront or scenario simulator are never touched."""
    rng = rng or random.Random()
    cutoff = time.time() - RESPONSE_DELAY_SECONDS
    with get_db() as db:
        rows = db.execute(
            """SELECT s.session_id, s.customer_token, MIN(i.friction) friction FROM sessions s
               JOIN interventions i ON i.session_id=s.session_id
               WHERE s.source='seed' AND s.purchased=0 AND s.response_checked=0 AND i.ts<?
               GROUP BY s.session_id""", (cutoff,)).fetchall()
        db.executemany("UPDATE sessions SET response_checked=1 WHERE session_id=?", [(r["session_id"],) for r in rows])
    bought = 0
    for r in rows:
        if rng.random() < RESPONSE_PROBABILITY.get(r["friction"], 0.2):
            # Seed shoppers are keyed by session; the token is already anonymized, so reuse it as the ID.
            for etype, payload in (("payment_attempt", {"status": "success", "method": "upi"}), ("purchase", {})):
                _ingest_token(r["session_id"], r["customer_token"], etype, payload)
            bought += 1
    return bought


def _ingest_token(session_id: str, token: str, etype: str, payload: dict) -> None:
    """Queue an event for a session whose customer is already anonymized."""
    payload = {**payload, "_source": "seed"}
    with get_db() as db:
        db.execute("INSERT INTO events(session_id, customer_token, type, payload, ts) VALUES (?,?,?,?,?)",
                   (session_id, token, etype, json.dumps(payload), time.time()))


@router.post("/api/demo/seed")
def demo_seed(count: int = 30):
    rng = random.Random()
    for _ in range(max(1, min(count, 200))):
        sid = "BG-" + uuid.uuid4().hex[:8]
        cid = f"bg-shopper-{rng.randint(1, 10_000)}@example.com"
        for etype, payload in _journey(rng):
            ingest(EventIn(session_id=sid, customer_id=cid, type=etype, payload=payload, source="seed"))
    return {"seeded": count}
