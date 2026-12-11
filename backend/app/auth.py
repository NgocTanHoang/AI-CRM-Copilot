"""JWT authentication and shared role policy."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from app.db.sqlite import connect

ALL = ("admin", "sales", "support", "ai_engineer")
ENGINEERS = ("admin", "ai_engineer")
CRM_ROLES = {
    "customers": (("admin","sales","support"), ("admin","sales"), ("admin","sales")),
    "products": (("admin","sales","support"), ("admin",), ("admin",)),
    "orders": (("admin","sales","support"), ("admin","sales"), ("admin",)),
    "tickets": (("admin","support"), ("admin","support"), ("admin","support")),
    "leads": (("admin","sales"), ("admin","sales"), ("admin","sales")),
}
bearer = HTTPBearer(auto_error=False)


def secret(config) -> str:
    return config.jwt_secret.get_secret_value() or secrets.token_urlsafe(48)


def verify_password(password: str, stored: str) -> bool:
    method, rounds, salt, expected = stored.split("$")
    if method != "pbkdf2_sha256":
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds)).hex()
    return hmac.compare_digest(actual, expected)


def token(request: Request, user) -> dict:
    now = datetime.now(timezone.utc)
    access = jwt.encode({"sub": str(user["id"]), "iat": now, "exp": now + timedelta(hours=8)},
                        request.app.state.jwt_secret, algorithm="HS256")
    return {"access_token": access, "token_type": "bearer",
            "user": {key: user[key] for key in ("id","username","full_name","role")}}


def current_user(request: Request, creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    try:
        data = jwt.decode(creds.credentials if creds else "", request.app.state.jwt_secret,
                          algorithms=["HS256"], options={"require": ["exp","sub","iat"]})
        user_id = int(data["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise HTTPException(401, "Yêu cầu đăng nhập", headers={"WWW-Authenticate":"Bearer"}) from None
    with connect(request.app.state.config.db_path, readonly=True) as db:
        user = db.execute("SELECT id, username, full_name, role FROM users WHERE id=?", (user_id,)).fetchone()
    if not user:
        raise HTTPException(401, "Tài khoản không tồn tại")
    return dict(user)


def check_role(user: dict, roles) -> None:
    if user["role"] not in roles:
        raise HTTPException(403, "Bạn không có quyền thực hiện thao tác này")


def require_roles(roles):
    def dependency(user: dict = Depends(current_user)) -> dict:
        check_role(user, roles)
        return user
    return dependency
