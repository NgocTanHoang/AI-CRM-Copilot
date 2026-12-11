"""Monitoring and user feedback endpoints."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from app.auth import ENGINEERS, current_user, require_roles
from app.schemas import Evaluation, Feedback

router = APIRouter(prefix="/api/monitoring")
engineer = require_roles(ENGINEERS)


@router.get("/overview",dependencies=[Depends(engineer)])
def overview(request: Request):
    return request.app.state.monitor.aggregate()


@router.get("/provider-comparison",dependencies=[Depends(engineer)])
def providers(request: Request):
    return request.app.state.monitor.aggregate()["providers"]


@router.get("/logs",dependencies=[Depends(engineer)])
def logs(request: Request, provider: str | None=None, tool: str | None=None, status: str | None=None,
         flagged: bool=False, limit: int=Query(100,ge=1,le=500)):
    return request.app.state.monitor.logs(provider,tool,status,flagged,limit)


@router.get("/logs/{ident}",dependencies=[Depends(engineer)])
def detail(ident: str, request: Request):
    result = request.app.state.monitor.detail(ident)
    if result is None:
        raise HTTPException(404,"Không tìm thấy trace")
    return result


@router.post("/feedback")
def feedback(payload: Feedback, request: Request, user: dict=Depends(current_user)):
    if not request.app.state.monitor.feedback(payload.log_id,user["id"],payload.user_feedback,payload.feedback_note):
        raise HTTPException(404,"Không tìm thấy phản hồi của bạn")
    return {"updated":True}


@router.post("/evaluate",dependencies=[Depends(engineer)])
def evaluate(payload: Evaluation, request: Request):
    if not request.app.state.monitor.evaluate(payload.log_id,payload.hallucination_label,payload.feedback_note):
        raise HTTPException(404,"Không tìm thấy trace")
    return {"updated":True}
