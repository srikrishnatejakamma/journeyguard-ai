"""Module 1 (Student 1): storefront catalog and the mock payment gateway.

/mock-pay stands in for a real payment provider. It never charges anything.
"""
import random
import uuid

from fastapi import APIRouter
from pydantic import BaseModel

from . import config

router = APIRouter()

PRODUCTS = [
    {"id": "P1", "name": "Trail Running Shoes", "price": 3499, "shipping": 199, "delivery_days": "3-5", "emoji": "👟"},
    {"id": "P2", "name": "Noise-Cancelling Headphones", "price": 7999, "shipping": 0, "delivery_days": "2-4", "emoji": "🎧"},
    {"id": "P3", "name": "Stainless Water Bottle", "price": 699, "shipping": 149, "delivery_days": "4-6", "emoji": "🧴"},
    {"id": "P4", "name": "Laptop Backpack", "price": 2199, "shipping": 149, "delivery_days": "3-5", "emoji": "🎒"},
    {"id": "P5", "name": "Smart Fitness Band", "price": 2999, "shipping": 99, "delivery_days": "5-7", "emoji": "⌚"},
    {"id": "P6", "name": "Ceramic Coffee Mug Set", "price": 899, "shipping": 179, "delivery_days": "6-8", "emoji": "☕"},
]
FREE_SHIPPING_THRESHOLD = 4999


@router.get("/api/products")
def products():
    return {"products": PRODUCTS, "free_shipping_threshold": FREE_SHIPPING_THRESHOLD}


class PayRequest(BaseModel):
    session_id: str
    amount: float
    method: str = "card"
    force: str | None = None  # "fail" or "success" to make demos repeatable


class PayConfig(BaseModel):
    failure_rate: float


@router.post("/mock-pay/charge")
def charge(req: PayRequest):
    if req.force == "fail":
        ok = False
    elif req.force == "success":
        ok = True
    else:
        ok = random.random() >= config.PAYMENT_FAILURE_RATE
    return {
        "transaction_id": "TXN-" + uuid.uuid4().hex[:10].upper(),
        "status": "success" if ok else "failed",
        "reason": None if ok else random.choice(["Bank declined", "OTP timeout", "Gateway error"]),
        "method": req.method,
        "amount": req.amount,
        "mock": True,
    }


@router.post("/mock-pay/config")
def set_config(cfg: PayConfig):
    config.PAYMENT_FAILURE_RATE = max(0.0, min(1.0, cfg.failure_rate))
    return {"failure_rate": config.PAYMENT_FAILURE_RATE}
