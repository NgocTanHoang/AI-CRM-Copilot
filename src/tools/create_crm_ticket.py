"""Validate and create CRM tickets using a serialized SQLite transaction."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.db.sqlite_client import connect
from src.schemas import TicketInput

VIETNAM = timezone(timedelta(hours=7))


def create_crm_ticket(path: Path, payload: TicketInput) -> dict[str, object]:
    """Allocate a unique daily ticket code and persist the ticket atomically."""
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        now = datetime.now(VIETNAM)
        prefix = f"TK-{now:%Y%m%d}-"
        seq = db.execute(
            """SELECT COALESCE(MAX(CAST(substr(ticket_code, ?) AS INTEGER)), 0) + 1
               FROM tickets WHERE ticket_code GLOB ?""", (len(prefix) + 1, prefix + "*"),
        ).fetchone()[0]
        record = {
            "ticket_code": f"{prefix}{seq:03d}", **payload.model_dump(),
            "status": "open", "created_at": now.isoformat(timespec="seconds"),
        }
        db.execute(
            """INSERT INTO tickets(ticket_code, customer_name, customer_contact, ticket_type,
                                   priority, lead_score, sentiment, summary, status, created_at)
               VALUES (:ticket_code, :customer_name, :customer_contact, :ticket_type,
                       :priority, :lead_score, :sentiment, :summary, :status, :created_at)""", record,
        )
    return record


def list_tickets(path: Path, limit: int) -> list[dict[str, object]]:
    with connect(path, readonly=True) as db:
        return [dict(row) for row in db.execute("SELECT * FROM tickets ORDER BY id DESC LIMIT ?", (limit,))]
