"""Shared settings. Everything runs locally: no real cloud services are used."""
from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "journeyguard.db"

# Mock object storage (stands in for a cloud bucket such as S3)
MOCK_BUCKET = BASE_DIR / "mock_bucket"
MOCK_BUCKET.mkdir(exist_ok=True)

# Internal "service" calls go over HTTP to this server, the way cloud services call each other.
SELF_URL = os.environ.get("JG_SELF_URL", "http://127.0.0.1:8000")

# MOCK_MODE keeps the switch to real services in one place. Only mocks are implemented.
MOCK_MODE = True

# Background worker / scheduler interval in seconds
WORKER_INTERVAL = 1.5

# Mock payment gateway: chance that a payment fails when the caller does not force a result
PAYMENT_FAILURE_RATE = 0.2

# Risk level thresholds (proposed; adjust after model evaluation)
HIGH_RISK = 0.70
MEDIUM_RISK = 0.30

# Minimum risk before the recovery engine intervenes for a detected friction
INTERVENE_RISK = 0.30
