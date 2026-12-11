"""Validated API and tool contracts."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from src.config import ProviderName

ToolName = Literal["search_policy", "query_crm_db", "create_crm_ticket"]
Intent = Literal["policy", "crm_query", "crm_ticket", "general"]
Priority = Literal["low", "medium", "high", "urgent"]
TicketType = Literal["lead_sales", "complaint", "support"]
Sentiment = Literal["positive", "neutral", "negative"]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
MessageText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class Payload(BaseModel):
    """Reject unknown fields and implicit type coercion."""

    model_config = ConfigDict(extra="forbid", strict=True)


class ChatRequest(Payload):
    session_id: Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,80}$")]
    message: MessageText
    provider_override: ProviderName | None = None


class FeedbackRequest(Payload):
    log_id: int = Field(gt=0)
    user_feedback: int = Field(ge=-1, le=1)
    is_hallucination: bool
    feedback_note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None

    @field_validator("user_feedback")
    @classmethod
    def valid_vote(cls, value: int) -> int:
        if value not in (-1, 1):
            raise ValueError("Expected 1 or -1")
        return value


class SearchPolicyInput(Payload):
    query: MessageText
    top_k: int = Field(default=3, ge=1, le=5)


class QueryCRMInput(Payload):
    natural_language_question: MessageText


class TicketInput(Payload):
    customer_name: ShortText
    customer_contact: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=160, pattern=
            r"^(\+?[0-9][0-9 .()-]{7,18}[0-9]|[^\s@<>;]+@[^\s@<>;]+\.[^\s@<>;]+)$")
    ]
    ticket_type: TicketType
    priority: Priority
    lead_score: int = Field(ge=0, le=100)
    sentiment: Sentiment
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class SQLDraft(Payload):
    sql: str = Field(min_length=1, max_length=4000)


class AnswerDraft(Payload):
    answer: str = Field(min_length=1, max_length=6000)


class PolicyDraft(Payload):
    evidence_ids: list[int] = Field(max_length=3)


class PolicyHit(Payload):
    source: str
    text: str
    score: float


class ToolTrace(Payload):
    input: dict[str, object] = Field(default_factory=dict)
    output: dict[str, object] = Field(default_factory=dict)
    error: str | None = None


class ProviderAttempt(Payload):
    stage: str
    provider: ProviderName
    status: Literal["ok", "failed"]
    detail: str | None = None


class Metrics(Payload):
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: float
    provider: ProviderName | None = None
    model: str | None = None
    fallback_used: bool = False
    pricing_complete: bool = True
    provider_attempts: list[ProviderAttempt] = Field(default_factory=list)


class ChatResponse(Payload):
    log_id: int
    answer: str
    intent: Intent
    tool_called: ToolName | None
    tool_trace: ToolTrace
    sources: list[str]
    metrics: Metrics
