"""Validated chat, tool and observation inputs."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

Role = Literal["admin","sales","support","ai_engineer"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Login(Strict):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


class Demo(Strict):
    role: Role


class Chat(Strict):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: int | None = Field(default=None, gt=0)
    provider_override: str | None = None


class Search(Strict):
    query: str = Field(min_length=1, max_length=4000)
    top_k: int | None = Field(default=None, ge=1, le=10)


class Query(Strict):
    natural_language_question: str = Field(min_length=1, max_length=4000)


class DraftSQL(Strict):
    sql: str = Field(min_length=1, max_length=4000)


class IntentRoute(Strict):
    intent: Literal["policy_rag","crm_sql","create_ticket","create_lead","multi_step_warranty","multi_step_inventory_lead","general_chat"]
    confidence: float = Field(ge=0, le=1)
    reasoning: str = Field(max_length=300)


class TicketDraft(Strict):
    subject: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=2000)
    category: Literal["warranty_repair","delivery","refund","general"] = "general"
    sentiment: Literal["positive","neutral","negative"] = "negative"
    priority: Literal["low","medium","high","urgent"] = "medium"


class Ticket(Strict):
    customer_name: str = Field(min_length=1, max_length=180)
    customer_id: int | None = Field(default=None, gt=0)
    subject: str = Field(min_length=1, max_length=180)
    description: str = Field(min_length=1, max_length=2000)
    category: Literal["warranty_repair","delivery","refund","general"]
    sentiment: Literal["positive","neutral","negative"]
    priority: Literal["low","medium","high","urgent"]
    assigned_department: Literal["support","sales","logistics","finance","repair"]


class Lead(Strict):
    contact_name: str = Field(min_length=1, max_length=180)
    contact_info: str = Field(min_length=8, max_length=180, pattern=r"^(?:\+?[0-9 .()-]{8,20}|[^\s@]+@[^\s@]+\.[^\s@]+)$")
    company: str = Field(max_length=180)
    need_summary: str = Field(min_length=1, max_length=2000)
    estimated_value: int = Field(ge=0, le=10**15)
    has_clear_need: bool
    has_defined_budget: bool
    has_specific_timeline: bool


class Confirmation(Strict):
    action_id: str = Field(min_length=20, max_length=64)
    confirmed: bool


class Feedback(Strict):
    log_id: int = Field(gt=0)
    user_feedback: Literal[1,-1]
    feedback_note: str | None = Field(default=None, max_length=1000)


class Evaluation(Strict):
    log_id: int = Field(gt=0)
    hallucination_label: Literal["grounded","hallucinated"]
    feedback_note: str | None = Field(default=None, max_length=1000)
