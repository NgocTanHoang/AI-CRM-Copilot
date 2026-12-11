"""Local Streamlit workspace for Sales, CSKH and engineering."""

import os
from typing import Any
from uuid import uuid4

import httpx
import streamlit as st

API = os.getenv("CRM_API_URL", "http://127.0.0.1:8000").rstrip("/")
PROVIDERS = {"Auto": None, "OpenAI": "openai", "Gemini": "gemini", "Mock": "mock"}

st.set_page_config(page_title="TechViet CRM Copilot", page_icon="💬", layout="wide")


def call_api(method: str, path: str, **kwargs: Any) -> Any:
    """Display an actionable local API error and keep the current screen usable."""
    try:
        response = httpx.request(method, f"{API}{path}", timeout=httpx.Timeout(180, connect=3), **kwargs)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as error:
        st.error(f"API trả mã {error.response.status_code}. Kiểm tra dữ liệu gửi hoặc nhật ký máy chủ.")
    except httpx.RequestError:
        st.error("Không kết nối được Copilot API. Kiểm tra tiến trình Uvicorn và CRM_API_URL.")
    return None


def render_turn(turn: dict[str, Any]) -> None:
    result = turn["response"]
    log_id = result["log_id"]
    with st.chat_message("user"):
        st.markdown(turn["message"])
    with st.chat_message("assistant"):
        st.markdown(result["answer"])
        if result["sources"]:
            st.caption("Nguồn · " + " · ".join(result["sources"]))
        metrics = result["metrics"]
        provider = metrics["provider"] or "—"
        st.caption(f"{provider} · {metrics['latency_ms']:.0f} ms")
        with st.expander("Tool Execution Trace"):
            st.write(result["tool_called"] or "Không gọi công cụ")
            trace = result["tool_trace"]
            if trace["error"]:
                st.warning(trace["error"])
            for sql in trace["output"].get("sql_attempts", []):
                st.code(sql, language="sql")
            st.json(trace)
            st.json(metrics)
        feedback = f"feedback_{log_id}"
        if feedback in st.session_state:
            st.caption(st.session_state[feedback])
        left, right = st.columns(2)
        if left.button("Đạt", key=f"helpful_{log_id}", width="stretch"):
            vote(log_id, 1)
        if right.button("Chưa đạt / Sai lệch", key=f"flag_{log_id}", width="stretch"):
            vote(log_id, -1)


def vote(log_id: int, value: int) -> None:
    result = call_api(
        "POST", "/api/feedback",
        json={"log_id": log_id, "user_feedback": value, "is_hallucination": value == -1},
    )
    if result:
        st.session_state[f"feedback_{log_id}"] = (
            "Đã ghi nhận phản hồi hữu ích." if value == 1 else "Đã gắn cờ để rà soát."
        )
        st.rerun()


def dashboard() -> None:
    summary = call_api("GET", "/api/observability/summary")
    if summary is None:
        return
    cards = st.columns(5)
    cards[0].metric("Lượt chat", summary["total_requests"])
    cards[1].metric("Latency trung bình", f"{summary['avg_latency_ms']:,.0f} ms")
    cards[2].metric("Chi phí ước tính", f"${summary['total_estimated_cost_usd']:,.6f}")
    cards[3].metric("Tỷ lệ lỗi", f"{summary['error_rate']:.1%}")
    cards[4].metric("Tỷ lệ gắn cờ", f"{summary['flagged_rate']:.1%}")
    st.caption(f"P95 {summary['p95_latency_ms']:,.0f} ms · {summary['total_tokens']:,} token")
    tool_counts = summary["by_tool_called"]
    if tool_counts:
        st.bar_chart([{"Công cụ": name, "Lượt": count} for name, count in tool_counts.items()],
                     x="Công cụ", y="Lượt", height=220)
    st.subheader("Nhật ký chat")
    left, right = st.columns(2)
    flagged = left.checkbox("Chỉ lượt bị gắn cờ", value=True)
    errors = right.checkbox("Chỉ lượt có lỗi")
    rows = call_api("GET", "/api/observability/logs",
                    params={"only_flagged": flagged, "has_error": errors})
    if rows:
        st.dataframe(rows, hide_index=True, width="stretch", column_order=[
            "id", "created_at", "user_query", "assistant_response", "provider_used", "tool_called",
            "latency_ms", "error_message", "user_feedback", "is_hallucination", "feedback_note",
        ])
    elif rows is not None:
        st.info("Chưa có lượt chat phù hợp với bộ lọc.")


st.title("TechViet CRM Copilot")
with st.sidebar:
    provider_label = st.selectbox("Nhà cung cấp LLM", list(PROVIDERS))
    if st.button("Cuộc trò chuyện mới", width="stretch"):
        st.session_state.pop("turns", None)
        st.session_state.pop("crm_session_id", None)

if "crm_session_id" not in st.session_state:
    st.session_state.crm_session_id = uuid4().hex
    st.session_state.turns = []

chat, observations, tickets = st.tabs(["Chat Copilot", "Observability Dashboard", "CRM Tickets"])
with chat:
    for item in st.session_state.turns:
        render_turn(item)
    if message := st.chat_input("Hỏi về đơn hàng, tồn kho hoặc chính sách TechViet"):
        with st.spinner("Đang xử lý yêu cầu…"):
            result = call_api("POST", "/api/chat", json={
                "session_id": st.session_state.crm_session_id,
                "message": message, "provider_override": PROVIDERS[provider_label],
            })
        if result is not None:
            turn = {"message": message, "response": result}
            st.session_state.turns.append(turn)
            render_turn(turn)

with observations:
    dashboard()

with tickets:
    rows = call_api("GET", "/api/tickets")
    if rows:
        st.dataframe(rows, width="stretch", hide_index=True, column_order=[
            "ticket_code", "customer_name", "customer_contact", "ticket_type", "priority", "lead_score",
            "sentiment", "summary", "status", "created_at",
        ])
    elif rows is not None:
        st.info("Chưa có ticket. Ticket mới sẽ xuất hiện sau khi Copilot tiếp nhận yêu cầu.")
