"""Persist chat telemetry, feedback and dashboard aggregates."""

import json
import math
from pathlib import Path

from src.db.sqlite_client import connect
from src.schemas import ChatRequest, ChatResponse, FeedbackRequest


class Observability:
    def __init__(self, path: Path) -> None:
        self.path = path

    def history(self, session_id: str) -> list[dict[str, object]]:
        with connect(self.path, readonly=True) as db:
            rows = db.execute(
                """SELECT user_query, assistant_response, intent FROM chat_logs
                   WHERE session_id = ? ORDER BY id DESC LIMIT 5""", (session_id,),
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def record(self, request: ChatRequest, result: ChatResponse, error: str | None) -> int:
        metrics = result.metrics
        with connect(self.path) as db:
            cursor = db.execute(
                """INSERT INTO chat_logs(session_id, user_query, intent, provider_used,
                       model_used, tool_called, tool_input_json, tool_output_preview, assistant_response,
                       latency_ms, prompt_tokens, completion_tokens, estimated_cost_usd, error_message,
                       provider_attempts_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (request.session_id, request.message, result.intent, metrics.provider, metrics.model,
                 result.tool_called, json.dumps(result.tool_trace.input, ensure_ascii=False),
                 json.dumps(result.tool_trace.output, ensure_ascii=False)[:1500], result.answer,
                 metrics.latency_ms, metrics.prompt_tokens, metrics.completion_tokens,
                 metrics.estimated_cost_usd, error,
                 json.dumps([attempt.model_dump() for attempt in metrics.provider_attempts])),
            )
            assert cursor.lastrowid is not None
            return cursor.lastrowid

    def feedback(self, request: FeedbackRequest) -> bool:
        with connect(self.path) as db:
            cursor = db.execute(
                """UPDATE chat_logs SET user_feedback = ?, is_hallucination = ?, feedback_note = ?
                   WHERE id = ?""",
                (request.user_feedback, int(request.is_hallucination), request.feedback_note, request.log_id),
            )
            return cursor.rowcount == 1

    def logs(self, limit: int, only_flagged: bool, has_error: bool) -> list[dict[str, object]]:
        with connect(self.path, readonly=True) as db:
            rows = db.execute(
                """SELECT * FROM chat_logs
                   WHERE (? = 0 OR is_hallucination = 1 OR user_feedback = -1)
                     AND (? = 0 OR error_message IS NOT NULL)
                   ORDER BY id DESC LIMIT ?""", (only_flagged, has_error, limit),
            )
            return [dict(row) for row in rows]

    def summary(self) -> dict[str, object]:
        with connect(self.path, readonly=True) as db:
            db.execute("BEGIN")
            row = db.execute(
                """SELECT COUNT(*) AS total, AVG(latency_ms) AS avg_ms,
                          SUM(prompt_tokens) AS prompt, SUM(completion_tokens) AS completion,
                          SUM(estimated_cost_usd) AS cost, SUM(error_message IS NOT NULL) AS errors,
                          SUM(is_hallucination = 1) AS hallucinations, SUM(user_feedback = -1) AS dislikes,
                          SUM(is_hallucination = 1 OR COALESCE(user_feedback = -1, 0)) AS flagged
                   FROM chat_logs"""
            ).fetchone()
            total = row["total"]
            p95 = db.execute(
                "SELECT latency_ms FROM chat_logs ORDER BY latency_ms LIMIT 1 OFFSET ?",
                (max(0, math.ceil(total * 0.95) - 1),),
            ).fetchone()
            counts = {
                entry["name"]: entry["count"] for entry in db.execute(
                    """SELECT COALESCE(tool_called, 'none') AS name, COUNT(*) AS count
                       FROM chat_logs GROUP BY name"""
                )
            }
        denominator = total or 1
        prompt, completion = row["prompt"] or 0, row["completion"] or 0
        return {
            "total_requests": total, "avg_latency_ms": round(row["avg_ms"] or 0, 2),
            "p95_latency_ms": p95[0] if p95 else 0,
            "total_prompt_tokens": prompt, "total_completion_tokens": completion,
            "total_tokens": prompt + completion, "total_estimated_cost_usd": round(row["cost"] or 0, 8),
            "error_rate": (row["errors"] or 0) / denominator,
            "hallucination_rate": (row["hallucinations"] or 0) / denominator,
            "dislike_rate": (row["dislikes"] or 0) / denominator,
            "flagged_rate": (row["flagged"] or 0) / denominator,
            "by_tool_called": counts,
        }
