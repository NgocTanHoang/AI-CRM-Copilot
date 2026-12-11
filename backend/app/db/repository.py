"""Queries and mutations over allowlisted CRM resources."""
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal
from app.db.sqlite import connect
from app.services.crm_service import next_ticket_code, now
from uuid import uuid4


class CustomerFields(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    full_name: str = Field(min_length=1, max_length=180)
    email: str | None = None
    phone: str | None = None
    company: str | None = None
    tier: Literal["Standard","VIP","Enterprise"] = "Standard"


class ProductFields(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    sku: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=180)
    category: Literal["Laptop","Smartphone","Accessory"]
    price_vnd: int = Field(ge=0)
    stock_qty: int = Field(ge=0)
    warranty_months: int = Field(ge=0, le=120)
    status: Literal["active","discontinued"] = "active"


class OrderFields(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    order_code: str = Field(min_length=1, max_length=80)
    customer_id: int = Field(gt=0)
    total_amount: int = Field(ge=0)
    status: Literal["pending","shipping","completed","cancelled"]
    payment_status: Literal["paid","unpaid","refunded"]


class TicketFields(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    customer_id: int | None = Field(default=None, gt=0)
    subject: str = Field(min_length=1, max_length=180)
    description: str = Field(min_length=1, max_length=2000)
    category: Literal["warranty_repair","delivery","refund","general"]
    sentiment: Literal["positive","neutral","negative"] = "neutral"
    priority: Literal["low","medium","high","urgent"] = "medium"
    status: Literal["open","in_progress","resolved"] = "open"
    assigned_department: str = Field(min_length=1, max_length=80)
    assigned_to: int | None = Field(default=None, gt=0)


class LeadFields(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    customer_id: int | None = Field(default=None, gt=0)
    contact_name: str = Field(min_length=1, max_length=180)
    contact_info: str = Field(min_length=1, max_length=180)
    company: str | None = None
    need_summary: str = Field(min_length=1, max_length=2000)
    estimated_value: int = Field(default=0, ge=0)
    stage: Literal["New","Qualified","Proposal","Won","Lost"] = "New"
    assigned_to: int | None = Field(default=None, gt=0)


SCHEMAS = {"customers":CustomerFields,"products":ProductFields,"orders":OrderFields,
           "tickets":TicketFields,"leads":LeadFields}


def row_or_404(row):
    if row is None:
        raise HTTPException(404,"Không tìm thấy bản ghi")
    return dict(row)


class Repository:
    def __init__(self, path):
        self.path = path

    def records(self, resource, limit):
        with connect(self.path,readonly=True) as db:
            return [dict(r) for r in db.execute(f"SELECT * FROM {resource} ORDER BY id DESC LIMIT ?",(limit,))]

    def details(self, resource, ident, role):
        with connect(self.path,readonly=True) as db:
            result = row_or_404(db.execute(f"SELECT * FROM {resource} WHERE id=?",(ident,)).fetchone())
            if resource=="orders":
                result["order_items"] = [dict(r) for r in db.execute("""SELECT i.*,p.name,p.sku FROM order_items i
                    JOIN products p ON p.id=i.product_id WHERE order_id=?""",(ident,))]
                customer = db.execute("SELECT id,full_name,company FROM customers WHERE id=?",(result["customer_id"],)).fetchone()
                result["customer"] = dict(customer) if customer else None
            if resource=="tickets" and result.get("customer_id"):
                customer = db.execute("SELECT id,full_name,company FROM customers WHERE id=?",(result["customer_id"],)).fetchone()
                result["customer"] = dict(customer) if customer else None
            if resource=="customers":
                related = ["orders"] + (["tickets"] if role in ("admin","support") else []) + (["leads"] if role in ("admin","sales") else [])
                for table in related:
                    result[table] = [dict(r) for r in db.execute(f"SELECT * FROM {table} WHERE customer_id=?",(ident,))]
                result["total_spend"] = sum(r["total_amount"] for r in result["orders"] if r["status"]=="completed")
            return result

    def save(self, resource, values, ident=None):
        schema = SCHEMAS[resource]
        with connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            if ident is None:
                data = schema.model_validate(values).model_dump()
                if resource != "products":
                    data["created_at"] = now()
                if resource == "tickets":
                    data.update({"ticket_code":next_ticket_code(db),"created_by_ai":0})
                if resource == "leads":
                    data.update({"lead_score":0,"score_breakdown_json":"{}","tier":"Cold","created_by_ai":0})
                cols = ",".join(data)
                marks = ",".join("?" for _ in data)
                ident = db.execute(f"INSERT INTO {resource}({cols}) VALUES({marks})",tuple(data.values())).lastrowid
            else:
                row = row_or_404(db.execute(f"SELECT * FROM {resource} WHERE id=?",(ident,)).fetchone())
                data = schema.model_validate({**{k:row[k] for k in schema.model_fields},**values}).model_dump()
                if values:
                    columns = [name for name in data if name in values]
                    setters = ",".join(f"{name}=?" for name in columns)
                    db.execute(f"UPDATE {resource} SET {setters} WHERE id=?",
                               (*[data[name] for name in columns],ident))
            return row_or_404(db.execute(f"SELECT * FROM {resource} WHERE id=?",(ident,)).fetchone())

    def delete(self, resource, ident):
        with connect(self.path) as db:
            if not db.execute(f"DELETE FROM {resource} WHERE id=?",(ident,)).rowcount:
                raise HTTPException(404,"Không tìm thấy bản ghi")

    def dashboard(self):
        with connect(self.path,readonly=True) as db:
            counts = db.execute("""SELECT
                (SELECT count(*) FROM customers) AS total_customers,
                (SELECT count(*) FROM orders) AS total_orders,
                (SELECT coalesce(sum(total_amount),0) FROM orders WHERE status='completed') AS revenue,
                (SELECT count(*) FROM leads WHERE stage NOT IN ('Won','Lost')) AS active_leads,
                (SELECT count(*) FROM tickets WHERE status='open') AS open_tickets""").fetchone()
            result = dict(counts)
            result["monthly_revenue"] = [dict(r) for r in db.execute("""SELECT substr(created_at,1,7) AS month,
                sum(CASE WHEN status='completed' THEN total_amount ELSE 0 END) AS revenue FROM orders GROUP BY month ORDER BY month""")]
            result["ticket_status"] = [dict(r) for r in db.execute("SELECT status,count(*) AS count FROM tickets GROUP BY status")]
            result["recent_orders"] = [dict(r) for r in db.execute("SELECT order_code,status,created_at,total_amount FROM orders ORDER BY created_at DESC LIMIT 5")]
            result["recent_ai_activity"] = [dict(r) for r in db.execute("SELECT created_at,tool_called,status FROM chat_logs ORDER BY id DESC LIMIT 5")]
            return result
