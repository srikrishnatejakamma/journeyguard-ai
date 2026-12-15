"""Module 4 (Student 4): friction detection, AI reasoning and recovery.

- detect_frictions(): rule-based friction tagging with evidence.
- /mock-llm/reason stands in for a cloud LLM. It returns the same structured JSON a real LLM
  would be asked for, built from templates filled with the session's own details.
- /mock-notify/send stands in for a cloud notification service (email, SMS, push).
- run_recovery() is the workflow scheduler step: it scores changed sessions and intervenes.
"""
import json
import time

from fastapi import APIRouter
from pydantic import BaseModel

from . import config, service_client
from .db import get_db, row_to_dict

router = APIRouter()

OWNERS = {
    "payment": "Operations",
    "delivery": "Operations",
    "price": "Marketing",
    "product": "Product",
    "support": "Customer service",
}


def detect_frictions(s: dict) -> list[dict]:
    """Return friction tags, strongest first. Required: payment, delivery, price. Optional: support, product."""
    out = []
    if s["payment_failures"] >= 1:
        ev = [f"{s['payment_failures']} failed payment attempt(s)"]
        if s["idle_minutes"] >= 10:
            ev.append(f"{s['idle_minutes']:.0f} minutes idle at checkout after the failure")
        out.append({"type": "payment", "strength": 2 * s["payment_failures"] + (1 if s["idle_minutes"] >= 10 else 0), "evidence": ev})
    if s["delivery_checks"] >= 2:
        out.append({"type": "delivery", "strength": s["delivery_checks"], "evidence": [f"checked delivery dates {s['delivery_checks']} times"]})
    if s["removed_after_shipping"] >= 1:
        out.append({"type": "price", "strength": 2 * s["removed_after_shipping"],
                    "evidence": [f"removed {s['removed_after_shipping']} item(s) after shipping charges were shown"]})
    if s["negative_feedback"]:
        theme = s.get("feedback_theme") or "other"
        out.append({"type": "support", "strength": 3, "evidence": [f"negative feedback about {theme}: \"{(s.get('feedback_text') or '')[:80]}\""]})
    if s["product_views"] >= 8 and s["cart_items"] == 0:
        out.append({"type": "product", "strength": 1, "evidence": [f"viewed {s['product_views']} product pages without adding to cart"]})
    return sorted(out, key=lambda f: -f["strength"])


# ---------------- Mock LLM ----------------

class ReasonIn(BaseModel):
    session_id: str
    customer_token: str
    snapshot: dict
    frictions: list[dict]
    risk: dict


TEMPLATES = {
    "payment": {
        "cause": "Payment friction: the customer tried to pay but the payment did not go through.",
        "action": "Offer an alternative payment method (UPI, net banking or cash on delivery), keep the cart saved and send a one-tap retry link.",
        "message": "Your payment didn't go through, but your cart is saved. Would you like to try UPI or cash on delivery instead?",
    },
    "delivery": {
        "cause": "Delivery uncertainty: the customer keeps checking delivery dates before committing.",
        "action": "Show a clear delivery estimate on the cart page and offer express delivery where available.",
        "message": "Good news: your items can reach you in 3 to 5 days, and express delivery is available at checkout.",
    },
    "price": {
        "cause": "Pricing friction: the customer removed items after seeing the shipping charges.",
        "action": "Show how close the cart is to free shipping and offer an eligible shipping discount.",
        "message": "You're close to free shipping! Add a little more to your cart and shipping is on us.",
    },
    "support": {
        "cause": "Customer dissatisfaction: the customer left negative feedback.",
        "action": "Open a support ticket and send an agent-reviewed reply within the hour.",
        "message": "We're sorry about your experience. A support specialist is looking into it and will reach out shortly.",
    },
    "product": {
        "cause": "Product information friction: the customer browsed many products without choosing one.",
        "action": "Send an AI-generated comparison of the products the customer viewed most.",
        "message": "Still deciding? Here's a quick side-by-side comparison of the products you looked at.",
    },
}


@router.post("/mock-llm/reason")
def reason(req: ReasonIn):
    primary = req.frictions[0]
    t = TEMPLATES[primary["type"]]
    evidence = list(primary["evidence"])
    for d in req.risk.get("drivers", []):
        evidence.append(f"risk model driver: {d['feature']}")
    secondary = req.frictions[1]["type"] if len(req.frictions) > 1 else None
    action = t["action"]
    message = t["message"]
    if secondary == "delivery" and primary["type"] != "delivery":
        action += " Also show the delivery estimate."
        message += " Your order is estimated to arrive in 3 to 5 days."
    assisted = None
    if primary["type"] == "support" or req.snapshot.get("negative_feedback"):
        theme = req.snapshot.get("feedback_theme") or "your order"
        assisted = (f"Hi, thank you for telling us about the issue with {theme}. I'm sorry it wasn't the experience "
                    f"you expected. I've checked your session and I'd like to make this right: [agent to add resolution]. "
                    f"(Draft for agent review, not sent automatically.)")
    return {
        "likely_cause": t["cause"],
        "secondary_cause": secondary,
        "evidence": evidence,
        "recommended_action": action,
        "customer_message": message,
        "owning_team": OWNERS[primary["type"]],
        "assisted_reply": assisted,
        "model": "mock-llm-v1",
        "mock": True,
    }


# ---------------- Mock notification service ----------------

class NotifyIn(BaseModel):
    session_id: str
    customer_token: str
    channel: str  # in-app | team-queue | agent-ticket
    recipient: str
    message: str


@router.post("/mock-notify/send")
def notify(n: NotifyIn):
    with get_db() as db:
        cur = db.execute(
            "INSERT INTO notifications(session_id, customer_token, channel, recipient, message, ts) VALUES (?,?,?,?,?,?)",
            (n.session_id, n.customer_token, n.channel, n.recipient, n.message, time.time()),
        )
    return {"notification_id": cur.lastrowid, "delivered": True, "mock": True}


@router.get("/api/inbox")
def inbox(session_id: str | None = None, channel: str | None = None, limit: int = 50):
    q, args = "SELECT * FROM notifications WHERE 1=1", []
    if session_id:
        q += " AND session_id=?"
        args.append(session_id)
    if channel:
        q += " AND channel=?"
        args.append(channel)
    q += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    with get_db() as db:
        rows = db.execute(q, args).fetchall()
    return {"notifications": [row_to_dict(r) for r in rows]}


# ---------------- What-if explorer ----------------

class WhatIf(BaseModel):
    product_views: float = 0
    cart_items: float = 0
    removed_after_shipping: float = 0
    payment_failures: float = 0
    delivery_checks: float = 0
    idle_minutes: float = 0
    negative_feedback: float = 0


@router.post("/api/whatif")
def whatif(w: WhatIf):
    """Score a hypothetical session snapshot: risk from the model plus the friction rules that would fire."""
    from .module3_ml import predict, Snapshot  # local import keeps module boundaries visible
    snap = {k: (v if k == "idle_minutes" else int(v)) for k, v in w.model_dump().items()}
    risk = predict(Snapshot(**snap))
    frictions = detect_frictions({**snap, "feedback_text": "", "feedback_theme": None})
    would_intervene = bool(frictions) and risk["risk"] >= config.INTERVENE_RISK
    return {"risk": risk, "frictions": frictions, "would_intervene": would_intervene,
            "owner": OWNERS[frictions[0]["type"]] if frictions else None}


# ---------------- Recovery engine (scheduler step) ----------------

def run_recovery() -> int:
    with get_db() as db:
        rows = db.execute("SELECT * FROM sessions WHERE dirty=1").fetchall()
        db.execute("UPDATE sessions SET dirty=0 WHERE dirty=1")
    handled = 0
    for row in rows:
        s = dict(row)
        if s["purchased"]:
            with get_db() as db:
                db.execute("UPDATE sessions SET risk=0, risk_level='purchased' WHERE session_id=?", (s["session_id"],))
            continue
        risk = service_client.call("/mock-ml/predict", {k: s[k] for k in (
            "product_views", "cart_items", "removed_after_shipping", "payment_failures",
            "delivery_checks", "idle_minutes", "negative_feedback")})
        frictions = detect_frictions(s)
        primary = frictions[0]["type"] if frictions else None
        with get_db() as db:
            db.execute(
                "UPDATE sessions SET risk=?, risk_level=?, primary_friction=?, frictions=? WHERE session_id=?",
                (risk["risk"], risk["level"], primary, json.dumps(frictions), s["session_id"]),
            )
            already = primary and db.execute(
                "SELECT 1 FROM interventions WHERE session_id=? AND friction=?", (s["session_id"], primary)).fetchone()
        if not frictions or already or risk["risk"] < config.INTERVENE_RISK:
            continue
        out = service_client.call("/mock-llm/reason", {
            "session_id": s["session_id"], "customer_token": s["customer_token"],
            "snapshot": s, "frictions": frictions, "risk": risk,
        })
        with get_db() as db:
            db.execute(
                """INSERT OR IGNORE INTO interventions(session_id, customer_token, friction, owner_team, cause, evidence,
                   action, customer_message, assisted_reply, risk, ts) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (s["session_id"], s["customer_token"], primary, out["owning_team"], out["likely_cause"],
                 json.dumps(out["evidence"]), out["recommended_action"], out["customer_message"],
                 out["assisted_reply"], risk["risk"], time.time()),
            )
        base = {"session_id": s["session_id"], "customer_token": s["customer_token"]}
        service_client.call("/mock-notify/send", {**base, "channel": "in-app", "recipient": s["customer_token"], "message": out["customer_message"]})
        service_client.call("/mock-notify/send", {**base, "channel": "team-queue", "recipient": out["owning_team"],
                                                  "message": f"[{risk['level'].upper()} {risk['risk']:.0%}] {out['recommended_action']}"})
        if out["assisted_reply"]:
            service_client.call("/mock-notify/send", {**base, "channel": "agent-ticket", "recipient": "Customer service", "message": out["assisted_reply"]})
        handled += 1
    return handled
