"""Create the Phase 1 CRM schema and repeatable fictional seed data."""

import argparse
import calendar
import hashlib
import json
import random
import secrets
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "crm.db"
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from app.schemas import Lead
from app.services.crm_service import score
from scripts.seed_fixtures import CUSTOMERS, LEADS, PRODUCTS, TICKETS

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, full_name TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('admin','sales','support','ai_engineer')), password_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS customers (
 id INTEGER PRIMARY KEY, full_name TEXT NOT NULL, email TEXT, phone TEXT, company TEXT,
 tier TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS products (
 id INTEGER PRIMARY KEY, sku TEXT UNIQUE NOT NULL, name TEXT NOT NULL, category TEXT NOT NULL,
 price_vnd INTEGER NOT NULL, stock_qty INTEGER NOT NULL, warranty_months INTEGER NOT NULL, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS orders (
 id INTEGER PRIMARY KEY, order_code TEXT UNIQUE NOT NULL, customer_id INTEGER REFERENCES customers(id),
 total_amount INTEGER NOT NULL, status TEXT NOT NULL CHECK(status IN ('pending','shipping','completed','cancelled')),
 payment_status TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS order_items (
 id INTEGER PRIMARY KEY, order_id INTEGER REFERENCES orders(id), product_id INTEGER REFERENCES products(id),
 quantity INTEGER NOT NULL, unit_price INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS leads (
 id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id), contact_name TEXT NOT NULL,
 contact_info TEXT NOT NULL, company TEXT, need_summary TEXT NOT NULL, estimated_value INTEGER NOT NULL,
 lead_score INTEGER NOT NULL CHECK(lead_score BETWEEN 0 AND 100), score_breakdown_json TEXT NOT NULL,
 tier TEXT NOT NULL CHECK(tier IN ('Cold','Warm','Hot')),
 stage TEXT NOT NULL CHECK(stage IN ('New','Qualified','Proposal','Won','Lost')),
 assigned_to INTEGER REFERENCES users(id), created_by_ai INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tickets (
 id INTEGER PRIMARY KEY, ticket_code TEXT UNIQUE NOT NULL, customer_id INTEGER REFERENCES customers(id),
 subject TEXT NOT NULL, description TEXT NOT NULL, category TEXT NOT NULL,
 sentiment TEXT NOT NULL CHECK(sentiment IN ('positive','neutral','negative')),
 priority TEXT NOT NULL CHECK(priority IN ('low','medium','high','urgent')),
 status TEXT NOT NULL CHECK(status IN ('open','in_progress','resolved')),
 assigned_department TEXT NOT NULL, created_by_ai INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS conversations (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 customer_id INTEGER REFERENCES customers(id), title TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages (
 id INTEGER PRIMARY KEY, conversation_id INTEGER NOT NULL REFERENCES conversations(id),
 role TEXT NOT NULL CHECK(role IN ('user','assistant')), content TEXT NOT NULL,
 metadata_json TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS chat_logs (
 id INTEGER PRIMARY KEY, trace_id TEXT NOT NULL, conversation_id INTEGER REFERENCES conversations(id),
 message_id INTEGER REFERENCES messages(id), user_query TEXT NOT NULL, intent TEXT NOT NULL,
 provider TEXT, model_name TEXT, tool_called TEXT, tool_args_json TEXT, tool_output_preview TEXT,
 tool_execution_ms REAL, retrieval_score REAL, latency_ms REAL, prompt_tokens INTEGER, completion_tokens INTEGER,
 estimated_cost_usd REAL, status TEXT NOT NULL CHECK(status IN ('success','error')), error_message TEXT,
 user_feedback INTEGER CHECK(user_feedback IN (-1,1)),
 hallucination_label TEXT CHECK(hallucination_label IN ('grounded','hallucinated')),
 feedback_note TEXT, created_at TEXT NOT NULL);
"""


def password_hash(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600000).hex()
    return f"pbkdf2_sha256$600000${salt}${digest}"


def seed(path: Path = DB) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
        additions = {
            "users": {"email": "TEXT", "created_at": "TEXT"},
            "tickets": {"assigned_to": "INTEGER REFERENCES users(id)"},
            "chat_logs": {"user_id": "INTEGER REFERENCES users(id)", "steps_json": "TEXT NOT NULL DEFAULT '[]'",
                          "evaluation_note": "TEXT"},
        }
        for table, columns in additions.items():
            existing = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
            for column, definition in columns.items():
                if column not in existing:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        for i, role in enumerate(("admin", "sales", "support", "ai_engineer"), 1):
            db.execute("""INSERT OR IGNORE INTO users
                         (id,username,full_name,role,password_hash,email,created_at) VALUES(?,?,?,?,?,?,?)""",
                       (i, role, role.replace("_", " ").title(), role, password_hash(secrets.token_urlsafe(32)),
                        f"{role}@example.test", now.isoformat()))
            db.execute("UPDATE users SET email=?, created_at=? WHERE username=? AND email IS NULL",
                       (f"{role}@example.test", now.isoformat(), role))
        contacts = {}
        for ident, (name, local, domain, company, tier) in enumerate(CUSTOMERS, 1):
            email = f"{local}@{domain}.example"
            phone = f"{('090', '091', '098')[(ident - 1) % 3]}{100_000 + ident * 73:07d}"
            contacts[ident] = (name, email, company)
            db.execute("INSERT OR IGNORE INTO customers VALUES(?,?,?,?,?,?,?)",
                       (ident, name, email, phone, company, tier,
                        (now - timedelta(days=190 + ident * 3)).isoformat()))
        for ident, product in enumerate(PRODUCTS, 1):
            db.execute("INSERT OR IGNORE INTO products VALUES(?,?,?,?,?,?,?,?)",
                       (ident, f"TV-{ident:03}", *product, "active"))

        seed_orders(db, now)
        for ident, (summary, value, need, budget, timeline, stage, by_ai) in enumerate(LEADS, 1):
            name, email, company = contacts[ident]
            lead = Lead(contact_name=name, contact_info=email, company=company, need_summary=summary,
                        estimated_value=value, has_clear_need=need, has_defined_budget=budget,
                        has_specific_timeline=timeline)
            points, tier, breakdown = score(lead)
            db.execute("INSERT OR IGNORE INTO leads VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (ident, ident, name, email, company, summary, value, points,
                        json.dumps(breakdown), tier, stage, 2, by_ai,
                        (now - timedelta(days=ident * 4)).isoformat()))

        for ident, (subject, description, category, sentiment, priority, status, department, by_ai) in enumerate(TICKETS, 1):
            db.execute(
                """INSERT OR IGNORE INTO tickets
                   (id,ticket_code,customer_id,subject,description,category,sentiment,priority,status,
                    assigned_department,created_by_ai,created_at,assigned_to)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (ident, f"TK-{ident:03}", ident, subject, description, category, sentiment, priority,
                 status, department, by_ai, (now - timedelta(days=ident)).isoformat(), 3),
            )
        if not db.execute("SELECT 1 FROM chat_logs WHERE trace_id LIKE 'seed-%' LIMIT 1").fetchone():
            for i in range(30):
                tool = ("search_policy","query_crm_db","create_lead","create_crm_ticket")[i%4]
                db.execute("""INSERT INTO chat_logs(trace_id,user_id,user_query,intent,provider,model_name,
                           tool_called,latency_ms,prompt_tokens,completion_tokens,estimated_cost_usd,
                           status,error_message,user_feedback,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                           (f"seed-{i+1}",1,"Lượt xử lý minh họa",tool,
                            ("mock","groq","cerebras","openrouter","nvidia")[i%5],"demo",tool,
                            120+i*35,100+i,25,0,"error" if i%11==0 else "success",
                            "demo_timeout" if i%11==0 else None,-1 if i%7==0 else None,
                            (now-timedelta(days=i%14)).isoformat()))


def seed_orders(db: sqlite3.Connection, now: datetime) -> None:
    rng = random.Random(39)
    order_id = 0
    for age, (count, completed) in enumerate(((10, 6), (8, 7), (9, 6), (7, 5), (8, 5), (8, 4))):
        year, month_index = divmod(now.year * 12 + now.month - 1 - age, 12)
        month = month_index + 1
        last_day = now.day if age == 0 else calendar.monthrange(year, month)[1]
        dates = sorted((rng.randint(1, last_day) for _ in range(count)), reverse=True)
        for position, day in enumerate(dates):
            order_id += 1
            when = now.replace(year=year, month=month, day=day)
            status = "completed" if position < completed else ("shipping", "pending", "cancelled")[position % 3]
            payment = {"completed": "paid", "shipping": "paid", "pending": "unpaid", "cancelled": "refunded"}[status]
            ids = [1] if order_id == 1 else rng.sample(range(1, len(PRODUCTS) + 1), rng.choice((1, 1, 2, 2, 3)))
            lines = [(product_id, 1 if order_id == 1 else rng.choice((1, 1, 1, 2)),
                      PRODUCTS[product_id - 1][2]) for product_id in ids]
            amount = sum(qty * price for _, qty, price in lines)
            cursor = db.execute(
                "INSERT OR IGNORE INTO orders VALUES(?,?,?,?,?,?,?)",
                (order_id, f"DH{order_id:03}", (order_id - 1) % len(CUSTOMERS) + 1,
                 amount, status, payment, when.isoformat()),
            )
            if cursor.rowcount:
                db.executemany(
                    "INSERT INTO order_items(order_id,product_id,quantity,unit_price) VALUES(?,?,?,?)",
                    [(order_id, *line) for line in lines],
                )


def reset_database(path: Path) -> Path | None:
    """Build a fresh database and replace its contents via SQLite's backup API."""
    path.parent.mkdir(parents=True, exist_ok=True)
    backup = None
    with TemporaryDirectory(prefix="techviet-seed-") as folder:
        fresh = Path(folder) / "crm.db"
        seed(fresh)
        with closing(sqlite3.connect(fresh)) as source, closing(sqlite3.connect(path, timeout=15)) as target:
            if target.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                backup = path.with_name(f"{path.name}.{stamp}.bak")
                with closing(sqlite3.connect(backup)) as snapshot:
                    target.backup(snapshot)
            source.backup(target)
    return backup


if __name__ == "__main__":
    from app.config import Config

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset", action="store_true", help="Back up the current database and replace it with seed data.")
    args = parser.parse_args()
    destination = Config().db_path
    if args.reset:
        backup_path = reset_database(destination)
        if backup_path:
            print(f"Previous database backed up to: {backup_path}")
    else:
        seed(destination)
    print(f"Seed completed: {destination}")
