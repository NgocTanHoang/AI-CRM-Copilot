"""Credential login and optional access to seeded demo accounts."""
from fastapi import APIRouter, HTTPException, Request
from app.auth import token, verify_password
from app.db.sqlite import connect
from app.schemas import Demo, Login

router = APIRouter(prefix="/api/auth")


@router.post("/demo-login")
def demo_login(payload: Demo, request: Request):
    config = request.app.state.config
    if not config.demo_login:
        raise HTTPException(404,"Đăng nhập demo đã tắt")
    with connect(config.db_path,readonly=True) as db:
        user = db.execute("SELECT * FROM users WHERE username=? AND role=?", (payload.role,payload.role)).fetchone()
    if not user:
        raise HTTPException(404,"Chưa có tài khoản demo")
    return token(request,user)


@router.post("/login")
def login(payload: Login, request: Request):
    with connect(request.app.state.config.db_path,readonly=True) as db:
        user = db.execute("SELECT * FROM users WHERE username=?", (payload.username,)).fetchone()
    if not user or not verify_password(payload.password,user["password_hash"]):
        raise HTTPException(401,"Thông tin đăng nhập không hợp lệ")
    return token(request,user)
