"""Admin runtime settings without credential disclosure."""
from fastapi import APIRouter, Depends, HTTPException, Request
from app.auth import require_roles
from app.config import Runtime, PROVIDERS

router = APIRouter(prefix="/api/settings",dependencies=[Depends(require_roles(("admin",)))])


@router.get("")
def settings(request: Request):
    state = request.app.state
    return {**state.settings.load().model_dump(),
            "providers":{name:bool(state.config.provider(name)[0]) for name in PROVIDERS} | {"mock":True}}


@router.put("")
def update(payload: Runtime, request: Request):
    if payload.default_provider not in {*PROVIDERS,"mock"}:
        raise HTTPException(422,"Provider không hợp lệ")
    return request.app.state.settings.save(payload)
