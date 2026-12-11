"""Route a chat turn, execute one tool, and persist the result and metrics."""

import logging
import re
from dataclasses import asdict
from time import perf_counter

from pydantic import ValidationError

from src.agent import prompts
from src.config import ProviderName, Settings
from src.db.observability import Observability
from src.llm.base import LLMRequest, ProviderUnavailable, ToolSpec
from src.llm.gateway import Gateway, Usage
from src.llm.mock_provider import is_meta_instruction, ticket_kind
from src.schemas import (
    AnswerDraft, ChatRequest, ChatResponse, Intent, PolicyDraft, QueryCRMInput,
    SearchPolicyInput, SQLDraft, TicketInput, ToolName, ToolTrace,
)
from src.tools.create_crm_ticket import create_crm_ticket
from src.tools.query_crm_db import SQLRejected, SQLSyntaxError, query_crm_db
from src.tools.search_policy import PolicySearch, normalize

logger = logging.getLogger(__name__)
TOOLS = (
    ToolSpec("search_policy", "Tìm chính sách và chương trình ưu đãi TechViet.", SearchPolicyInput),
    ToolSpec("query_crm_db", "Tra cứu chỉ đọc đơn hàng, tồn kho, giá và doanh thu.", QueryCRMInput),
    ToolSpec("create_crm_ticket", "Ghi yêu cầu tư vấn, hỗ trợ hoặc khiếu nại của khách hàng.", TicketInput),
)
INTENTS: dict[str, tuple[ToolName, Intent]] = {
    "search_policy": ("search_policy", "policy"),
    "query_crm_db": ("query_crm_db", "crm_query"),
    "create_crm_ticket": ("create_crm_ticket", "crm_ticket"),
}
NO_POLICY = "Tôi chưa tìm thấy thông tin phù hợp trong tài liệu chính sách TechViet Retail."
NEED_CONTACT = "Để tạo phiếu, vui lòng cung cấp tên, số điện thoại hoặc email và mô tả yêu cầu trong cùng một tin nhắn."


class TicketNeedsDetails(ValueError):
    """No ticket write was authorized by the current message."""


class Orchestrator:
    def __init__(self, settings: Settings, gateway: Gateway | None = None) -> None:
        self.settings = settings
        self.gateway = gateway if gateway is not None else Gateway(settings)
        self.observability = Observability(settings.db_path)
        self.policy = PolicySearch(settings.chroma_path, settings.knowledge_path)

    def chat(self, request: ChatRequest) -> ChatResponse:
        """Process and log a user turn with request-local usage tracking."""
        started = perf_counter()
        usage, trace = Usage(), ToolTrace()
        sources: list[str] = []
        error: str | None = None
        tool: ToolName | None = None
        intent: Intent = "general"
        override = request.provider_override
        try:
            history = self.observability.history(request.session_id)
            context = {"message": request.message, "history": history}
            if is_meta_instruction(request.message):
                answer = "Tôi có thể hỗ trợ các yêu cầu nghiệp vụ của TechViet Retail. Vui lòng mô tả thông tin bạn cần."
            else:
                routed = self.gateway.generate(LLMRequest("route", prompts.ROUTER, context, TOOLS), usage, override)
                if not routed.tool_calls:
                    if ticket_kind(request.message):
                        intent, answer = "crm_ticket", NEED_CONTACT
                    else:
                        answer = self._answer(context, usage, override)
                else:
                    call = routed.tool_calls[0]
                    tool, intent = INTENTS[call.name]
                    trace.input = call.arguments
                    if tool == "search_policy":
                        payload = SearchPolicyInput.model_validate(call.arguments)
                        answer, sources = self._policy(payload, request.message, trace, usage, override)
                    elif tool == "query_crm_db":
                        payload = QueryCRMInput.model_validate(call.arguments)
                        self._query(payload, trace, usage, override)
                        answer = self._answer({"message": request.message, "output": trace.output}, usage, override)
                    else:
                        payload = TicketInput.model_validate(call.arguments)
                        trace.output = self._ticket(payload, request.message)
                        answer = f"Đã tiếp nhận yêu cầu. Mã phiếu TechViet của bạn là **{trace.output['ticket_code']}**."
        except TicketNeedsDetails:
            answer = NEED_CONTACT
            trace.error = "Thiếu thông tin xác thực từ nội dung tin nhắn để tạo phiếu."
        except (SQLRejected, SQLSyntaxError) as exc:
            error = "crm_query_rejected" if isinstance(exc, SQLRejected) else "crm_sql_syntax"
            answer = "Tôi chưa thể tra cứu CRM cho câu hỏi này. Vui lòng nêu rõ mã đơn, SKU hoặc tiêu chí cần tìm."
            trace.error = answer
        except (ValidationError, ProviderUnavailable):
            error = "model_response_unavailable"
            answer = "Copilot chưa xử lý được yêu cầu. Vui lòng thử lại."
            trace.error = answer
        except Exception as exc:
            logger.error("Chat processing failed: %s", type(exc).__name__)
            error = type(exc).__name__
            answer = "Có lỗi khi xử lý yêu cầu. Vui lòng thử lại."
            trace.error = answer

        result = ChatResponse(
            log_id=0, answer=answer, intent=intent, tool_called=tool, tool_trace=trace,
            sources=sources, metrics=usage.metrics(started),
        )
        result.log_id = self.observability.record(request, result, error)
        return result

    def _answer(self, data: dict[str, object], usage: Usage, override: ProviderName | None) -> str:
        request = LLMRequest("answer", prompts.SYNTHESIS, data, response_schema=AnswerDraft)
        return self.gateway.generate(request, usage, override).output(AnswerDraft).answer

    def _policy(self, payload: SearchPolicyInput, message: str, trace: ToolTrace,
                usage: Usage, override: ProviderName | None) -> tuple[str, list[str]]:
        hits, backend = self.policy.search(payload.query, payload.top_k)
        evidence = [item.model_dump() for item in hits]
        trace.output = {"backend": backend, "hits": evidence}
        if not hits:
            return NO_POLICY, []
        request = LLMRequest(
            "policy", prompts.POLICY, {"message": message, "evidence": evidence}, response_schema=PolicyDraft,
        )
        chosen = self.gateway.generate(request, usage, override).output(PolicyDraft)
        selected = [hits[index] for index in dict.fromkeys(chosen.evidence_ids) if 0 <= index < len(hits)]
        if not selected:
            return NO_POLICY, []
        trace.output["selected_evidence_ids"] = [index for index in dict.fromkeys(chosen.evidence_ids) if 0 <= index < len(hits)]
        sources = list(dict.fromkeys(item.source for item in selected))
        return "\n\n".join(f"{item.text}\n\n_Nguồn: {item.source}_" for item in selected), sources

    def _query(self, payload: QueryCRMInput, trace: ToolTrace, usage: Usage, override: ProviderName | None) -> None:
        data = {"message": payload.natural_language_question}
        request = LLMRequest("sql", prompts.SQL, data, response_schema=SQLDraft)
        attempts: list[str] = []
        trace.output = {"sql_attempts": attempts}
        sql = self.gateway.generate(request, usage, override).output(SQLDraft).sql
        attempts.append(sql)
        try:
            result = query_crm_db(self.settings.db_path, sql)
        except SQLSyntaxError as error:
            repair = LLMRequest("sql", prompts.SQL, {**data, "previous_sql": sql, "sqlite_error": str(error)},
                                response_schema=SQLDraft)
            sql = self.gateway.generate(repair, usage, override).output(SQLDraft).sql
            attempts.append(sql)
            result = query_crm_db(self.settings.db_path, sql)
        trace.output.update({"sql": sql, **asdict(result)})

    def _ticket(self, payload: TicketInput, message: str) -> dict[str, object]:
        # Only the current user turn may authorize a write or supply contact information.
        if ticket_kind(message) != payload.ticket_type:
            raise TicketNeedsDetails
        name = normalize(payload.customer_name)
        if not re.search(rf"(?<!\w){re.escape(name)}(?!\w)", normalize(message)):
            raise TicketNeedsDetails
        contact = payload.customer_contact
        if "@" in contact:
            found = re.search(rf"(?<![\w.+-]){re.escape(contact)}(?![\w.-])", message, re.I)
        else:
            digits = re.sub(r"\D", "", contact)
            phone = r"[ .()-]*".join(digits)
            found = re.search(rf"(?<!\d)\+?{phone}(?!\d)", message)
        if not found:
            raise TicketNeedsDetails
        return create_crm_ticket(self.settings.db_path, payload)
