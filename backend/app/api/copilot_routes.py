"""Chat, conversation history and pending write decisions."""
import json
import logging
from time import perf_counter

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from app.auth import current_user
from app.db.sqlite import connect
from app.schemas import Chat, Confirmation
from app.services.orchestrator import read_messages
from app.llm.gateway import GatewayError

router = APIRouter(prefix="/api/copilot")
logger = logging.getLogger(__name__)


@router.post("/chat")
def chat(payload: Chat, request: Request, user: dict = Depends(current_user)):
    return request.app.state.agent.chat(user,payload)


@router.post("/chat/stream")
def chat_stream(payload: Chat, request: Request, user: dict = Depends(current_user)):
    started = perf_counter()

    def encode(event, data):
        return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    def events():
        stream = request.app.state.agent.chat_events(user, payload, started=started)
        try:
            for event, data in stream:
                yield encode(event, data)
        except (HTTPException, GatewayError) as exc:
            yield encode("error", {"message": str(exc.detail) if isinstance(exc, HTTPException) else str(exc)})
        except Exception:
            logger.exception("Copilot stream failed")
            yield encode("error", {"message": "Không thể hoàn tất câu trả lời."})
        finally:
            stream.close()

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control":"no-cache", "X-Accel-Buffering":"no"})


@router.get("/conversations")
def conversations(request: Request, user: dict = Depends(current_user)):
    with connect(request.app.state.config.db_path,readonly=True) as db:
        return [dict(row) for row in db.execute("SELECT * FROM conversations WHERE user_id=? ORDER BY updated_at DESC",(user["id"],))]


@router.get("/conversations/{ident}")
def conversation(ident: int, request: Request, user: dict = Depends(current_user)):
    with connect(request.app.state.config.db_path,readonly=True) as db:
        return {"id":ident,"messages":read_messages(db,user["id"],ident)}


@router.post("/confirm-action")
def confirm(payload: Confirmation, request: Request, user: dict = Depends(current_user)):
    return request.app.state.agent.confirm(user,payload)
