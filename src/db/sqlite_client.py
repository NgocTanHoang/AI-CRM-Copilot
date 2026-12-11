"""SQLite connections for trusted storage and generated CRM reads."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY, full_name TEXT NOT NULL, phone TEXT NOT NULL,
    email TEXT NOT NULL, tier TEXT NOT NULL CHECK(tier IN ('Standard','VIP','Enterprise')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY, sku TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
    category TEXT NOT NULL, price_vnd INTEGER NOT NULL CHECK(price_vnd >= 0),
    stock_qty INTEGER NOT NULL CHECK(stock_qty >= 0), warranty_months INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY, order_code TEXT NOT NULL UNIQUE,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL CHECK(quantity > 0), total_vnd INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending','shipping','delivered','cancelled')),
    order_date TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY, ticket_code TEXT NOT NULL UNIQUE,
    customer_name TEXT NOT NULL, customer_contact TEXT NOT NULL,
    ticket_type TEXT NOT NULL CHECK(ticket_type IN ('lead_sales','complaint','support')),
    priority TEXT NOT NULL CHECK(priority IN ('low','medium','high','urgent')),
    lead_score INTEGER NOT NULL CHECK(lead_score BETWEEN 0 AND 100),
    sentiment TEXT NOT NULL CHECK(sentiment IN ('positive','neutral','negative')),
    summary TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_logs (
    id INTEGER PRIMARY KEY, session_id TEXT NOT NULL, user_query TEXT NOT NULL,
    intent TEXT NOT NULL, provider_used TEXT, model_used TEXT, tool_called TEXT,
    tool_input_json TEXT NOT NULL, tool_output_preview TEXT NOT NULL,
    assistant_response TEXT NOT NULL, latency_ms REAL NOT NULL,
    prompt_tokens INTEGER NOT NULL, completion_tokens INTEGER NOT NULL,
    estimated_cost_usd REAL NOT NULL, error_message TEXT,
    user_feedback INTEGER CHECK(user_feedback IN (-1,1)),
    is_hallucination INTEGER NOT NULL DEFAULT 0 CHECK(is_hallucination IN (0,1)),
    feedback_note TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    provider_attempts_json TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS chat_logs_session_id ON chat_logs(session_id, id DESC);
"""


@contextmanager
def connect(path: Path, *, readonly: bool = False) -> Iterator[sqlite3.Connection]:
    """Close the connection even on errors. Start transactions only for writes."""
    if readonly:
        conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=2)
    else:
        conn = sqlite3.connect(path, timeout=5)
    try:
        conn.row_factory = sqlite3.Row
        if readonly:
            conn.execute("PRAGMA query_only = ON")
        else:
            conn.execute("PRAGMA foreign_keys = ON")
        with conn:
            yield conn
    finally:
        conn.close()


def initialize(path: Path) -> None:
    """Create the application schema if it is missing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(SCHEMA)
