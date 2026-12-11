"""FastAPI endpoints for the TechViet Retail MVP."""

import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from src.agent.orchestrator import Orchestrator
from src.config import Settings
from src.db.sqlite_client import connect, initialize
from src.schemas import ChatRequest, ChatResponse, FeedbackRequest
from src.tools.create_crm_ticket import list_tickets


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct an isolated app for local serving or FastAPI TestClient."""
    cfg = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        initialize(cfg.db_path)
        app.state.agent = Orchestrator(cfg)
        yield

    api = FastAPI(title="TechViet Retail CRM & CSKH Copilot", version="0.1.0", lifespan=lifespan)

    @api.exception_handler(sqlite3.Error)
    async def storage_error(_request: Request, _error: sqlite3.Error) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": "SQLite tạm thời không khả dụng."})

    @api.get("/api/health")
    def health(request: Request) -> dict[str, object]:
        try:
            with connect(cfg.db_path, readonly=True) as db:
                db.execute("SELECT 1 FROM chat_logs LIMIT 1").fetchone()
            sqlite_status = "ok"
        except sqlite3.Error:
            sqlite_status = "unavailable"
        vector = request.app.state.agent.policy.health()
        primary_is_ready = {
            "mock": True, "openai": bool(cfg.openai_api_key.get_secret_value()),
            "gemini": bool(cfg.gemini_api_key.get_secret_value()),
        }
        ready = sqlite_status == "ok" and vector["status"] == "ok" and primary_is_ready[cfg.primary_provider]
        return {
            "status": "ok" if ready else "degraded", "sqlite": {"status": sqlite_status},
            "vector_db": vector, "providers": {
                "primary": cfg.primary_provider, "fallback": cfg.fallback_provider,
                "configured": primary_is_ready,
                "models": {"openai": cfg.openai_model, "gemini": cfg.gemini_model, "mock": "mock-crm-v1"},
            },
        }

    @api.post("/api/chat", response_model=ChatResponse)
    def chat(payload: ChatRequest, request: Request) -> ChatResponse:
        return request.app.state.agent.chat(payload)

    @api.post("/api/feedback")
    def feedback(payload: FeedbackRequest, request: Request) -> dict[str, bool]:
        if not request.app.state.agent.observability.feedback(payload):
            raise HTTPException(status_code=404, detail="Không tìm thấy lượt chat.")
        return {"updated": True}

    @api.get("/api/observability/summary")
    def summary(request: Request) -> dict[str, object]:
        return request.app.state.agent.observability.summary()

    @api.get("/api/observability/logs")
    def logs(
        request: Request, limit: Annotated[int, Query(ge=1, le=200)] = 50,
        only_flagged: bool = False, has_error: bool = False,
    ) -> list[dict[str, object]]:
        return request.app.state.agent.observability.logs(limit, only_flagged, has_error)

    @api.get("/api/tickets")
    def tickets(limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[dict[str, object]]:
        return list_tickets(cfg.db_path, limit)

    return api


app = create_app()
