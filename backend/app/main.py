"""FastAPI entry point for the TechViet CRM backend."""
import sqlite3
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.api import auth_routes, copilot_routes, crm_routes, knowledge_routes, monitoring_routes, settings_routes
from app.auth import secret
from app.config import Config
from app.db.monitoring import Monitor
from app.db.repository import Repository
from app.services.orchestrator import Orchestrator
from app.services.rag_service import PolicyIndex
from app.services.settings_store import SettingsStore


def create_app(config: Config | None = None) -> FastAPI:
    config = config or Config()

    @asynccontextmanager
    async def lifespan(api):
        yield
        api.state.index.close()

    api = FastAPI(title="TechViet AI CRM Copilot",lifespan=lifespan)
    api.state.config = config
    api.state.jwt_secret = secret(config)
    api.state.index = PolicyIndex(config)
    api.state.settings = SettingsStore(config)
    api.state.repository = Repository(config.db_path)
    api.state.monitor = Monitor(config.db_path)
    api.state.agent = Orchestrator(config,api.state.index,api.state.settings)
    api.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:5173","http://localhost:5173"],
                       allow_methods=["*"],allow_headers=["Authorization","Content-Type"])
    for router in (auth_routes,crm_routes,copilot_routes,knowledge_routes,monitoring_routes,settings_routes):
        api.include_router(router.router)

    @api.get("/api/health")
    def health():
        from app.db.sqlite import connect
        sqlite_ok = vector_ok = False
        try:
            with connect(config.db_path,readonly=True) as db:
                db.execute("SELECT 1 FROM users LIMIT 1").fetchone()
                sqlite_ok = True
            with api.state.index.lock:
                vector_ok = api.state.index.open().collection_exists(config.qdrant_collection)
        except Exception:
            pass
        return {"status":"ok" if sqlite_ok and vector_ok else "degraded","sqlite":sqlite_ok,"qdrant":vector_ok}

    @api.exception_handler(sqlite3.IntegrityError)
    async def integrity(_request,_error):
        return JSONResponse(status_code=409,content={"detail":"Dữ liệu trùng hoặc đang được tham chiếu"})

    @api.exception_handler(ValidationError)
    async def invalid(_request,error):
        return JSONResponse(status_code=422,content={"detail":error.errors(include_context=False,include_input=False)})

    return api


app = create_app()
