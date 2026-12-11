"""Business rules for AI writes, executed inside the caller's transaction."""
import json
from datetime import datetime, timezone
from uuid import uuid4
from app.schemas import Lead, Ticket
from app.auth import check_role

WRITES = {"create_lead": ("admin","sales"), "create_crm_ticket": ("admin","support")}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def score(payload: Lead) -> tuple[int, str, dict]:
    value = payload.estimated_value
    points = {"need":30*payload.has_clear_need, "budget":25*payload.has_defined_budget,
              "timeline":20*payload.has_specific_timeline,
              "value":25 if value>=500_000_000 else 20 if value>=100_000_000 else 12 if value>=30_000_000 else 5}
    total = sum(points.values())
    return total, "Hot" if total>=75 else "Warm" if total>=45 else "Cold", points


def next_ticket_code(db) -> str:
    """Generate sequential human-readable ticket codes like TK-016."""
    next_id = db.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM tickets").fetchone()[0]
    return f"TK-{next_id:03d}"


def execute_write(db, user, name, args):
    check_role(user, WRITES[name])
    if name == "create_lead":
        lead = Lead.model_validate(args)
        total, tier, points = score(lead)
        cursor = db.execute("""INSERT INTO leads(contact_name,contact_info,company,need_summary,estimated_value,
                    lead_score,score_breakdown_json,tier,stage,assigned_to,created_by_ai,created_at)
                    VALUES(?,?,?,?,?,?,?,?, 'New',?,1,?)""",
                    (lead.contact_name,lead.contact_info,lead.company,lead.need_summary,lead.estimated_value,
                    total,json.dumps(points),tier,user["id"],now()))
        return {"id":cursor.lastrowid,"lead_score":total,"tier":tier,"score_breakdown_json":points}
    ticket = Ticket.model_validate(args)
    code = next_ticket_code(db)
    cursor = db.execute("""INSERT INTO tickets(ticket_code,customer_id,subject,description,category,sentiment,priority,
                status,assigned_department,created_by_ai,created_at) VALUES(?,?,?,?,?,?,?,'open',?,1,?)""",
               (code,ticket.customer_id,ticket.subject,ticket.description,ticket.category,ticket.sentiment,
                ticket.priority,ticket.assigned_department,now()))
    return {"id":cursor.lastrowid,"ticket_code":code}
