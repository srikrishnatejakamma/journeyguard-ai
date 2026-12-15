"""SQLite helpers. One small database stands in for the cloud database and the event stream."""
import json
import sqlite3
from contextlib import contextmanager

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    customer_token TEXT NOT NULL,
    type TEXT NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}',
    ts REAL NOT NULL,
    processed INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_events_processed ON events(processed, id);

CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    customer_token TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'live',
    started REAL NOT NULL,
    updated REAL NOT NULL,
    product_views INTEGER NOT NULL DEFAULT 0,
    cart_items INTEGER NOT NULL DEFAULT 0,
    cart_removals INTEGER NOT NULL DEFAULT 0,
    shipping_viewed INTEGER NOT NULL DEFAULT 0,
    removed_after_shipping INTEGER NOT NULL DEFAULT 0,
    payment_attempts INTEGER NOT NULL DEFAULT 0,
    payment_failures INTEGER NOT NULL DEFAULT 0,
    delivery_checks INTEGER NOT NULL DEFAULT 0,
    idle_minutes REAL NOT NULL DEFAULT 0,
    negative_feedback INTEGER NOT NULL DEFAULT 0,
    feedback_text TEXT,
    feedback_theme TEXT,
    purchased INTEGER NOT NULL DEFAULT 0,
    recovered INTEGER NOT NULL DEFAULT 0,
    dirty INTEGER NOT NULL DEFAULT 0,
    risk REAL,
    risk_level TEXT,
    primary_friction TEXT,
    frictions TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS interventions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    customer_token TEXT NOT NULL,
    friction TEXT NOT NULL,
    owner_team TEXT NOT NULL,
    cause TEXT NOT NULL,
    evidence TEXT NOT NULL,
    action TEXT NOT NULL,
    customer_message TEXT NOT NULL,
    assisted_reply TEXT,
    risk REAL NOT NULL,
    ts REAL NOT NULL,
    UNIQUE(session_id, friction)
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    customer_token TEXT NOT NULL,
    channel TEXT NOT NULL,
    recipient TEXT NOT NULL,
    message TEXT NOT NULL,
    ts REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS request_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    service TEXT NOT NULL,
    method TEXT NOT NULL,
    path TEXT NOT NULL,
    status INTEGER NOT NULL,
    ms REAL NOT NULL,
    ts REAL NOT NULL
);
"""

TABLES = ["events", "sessions", "interventions", "notifications", "request_log"]


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


@contextmanager
def get_db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


MIGRATIONS = [
    # Simulated customer response to a recovery nudge has been decided for this session
    "ALTER TABLE sessions ADD COLUMN response_checked INTEGER NOT NULL DEFAULT 0",
]


def init_db() -> None:
    with get_db() as db:
        db.executescript(SCHEMA)
        for sql in MIGRATIONS:
            try:
                db.execute(sql)
            except sqlite3.OperationalError:
                pass  # already applied


def reset_db() -> None:
    with get_db() as db:
        for t in TABLES:
            db.execute(f"DELETE FROM {t}")


def row_to_dict(row) -> dict:
    d = dict(row)
    for key in ("payload", "frictions", "evidence"):
        if key in d and isinstance(d[key], str):
            try:
                d[key] = json.loads(d[key])
            except json.JSONDecodeError:
                pass
    return d
