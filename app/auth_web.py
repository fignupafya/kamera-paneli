"""Panel şifresinin web tarafı: koruma katmanı ve giriş/çıkış uçları.

Şifre tanımlıysa giriş yapılmamış hiçbir istek uygulamaya ulaşmaz: API 401 döner, sayfalar giriş
ekranına yönlenir, WebSocket (canlı görüntü) bağlantısı kapatılır. Yalnızca giriş sayfası ve onun
dosyaları açıktır.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from http.cookies import SimpleCookie

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import BaseModel

from app.auth import COOKIE_NAME, LoginLimiter, Sessions, verify_password

PUBLIC_PATHS = frozenset({
    "/login.html", "/style.css", "/js/login.js", "/js/i18n.js", "/js/i18n-en.js", "/favicon.ico",
    "/api/auth/login", "/api/auth/status",
})


@dataclass
class AuthState:
    password_hash: str
    sessions: Sessions | None
    limiter: LoginLimiter = field(default_factory=LoginLimiter)

    @property
    def enabled(self) -> bool:
        return bool(self.password_hash)

    def allows(self, cookie_header: str | None) -> bool:
        if not self.enabled:
            return True
        return self.sessions.valid(_cookie(cookie_header, COOKIE_NAME))


def _cookie(header: str | None, name: str) -> str | None:
    if not header:
        return None
    jar = SimpleCookie()
    try:
        jar.load(header)
    except Exception:  # bozuk çerez başlığı: oturum yok say
        return None
    return jar[name].value if name in jar else None


class AuthGuard:
    """ASGI katmanı: HTTP ve WebSocket isteklerini oturum çerezine göre süzer."""

    def __init__(self, app, auth: AuthState):
        self.app = app
        self.auth = auth

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket") or not self.auth.enabled or scope["path"] in PUBLIC_PATHS:
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1"): v.decode("latin-1") for k, v in scope.get("headers", [])}
        if self.auth.allows(headers.get("cookie")):
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            return await send({"type": "websocket.close", "code": 4401})
        if scope["path"].startswith("/api/"):
            response: Response = JSONResponse({"detail": "Giriş yapmanız gerekiyor."}, status_code=401)
        else:
            response = RedirectResponse("/login.html", status_code=303)
        await response(scope, receive, send)


# ---------------------------------------------------------------- giriş / çıkış

router = APIRouter(prefix="/api/auth")


class LoginIn(BaseModel):
    password: str
    remember: bool = False


def _auth(request: Request) -> AuthState:
    return request.app.state.auth


@router.get("/status")
def status(request: Request) -> dict:
    auth = _auth(request)
    return {"enabled": auth.enabled, "authenticated": auth.allows(request.headers.get("cookie"))}


@router.post("/login")
def login(body: LoginIn, request: Request) -> Response:
    auth = _auth(request)
    if not auth.enabled:
        return JSONResponse({"ok": True})
    address = request.client.host if request.client else "?"
    wait = auth.limiter.wait_seconds(address)
    if wait:
        raise HTTPException(429, f"Çok fazla yanlış deneme. {wait} saniye sonra tekrar deneyin.")
    if not verify_password(body.password, auth.password_hash):
        auth.limiter.failed(address)
        raise HTTPException(401, "Şifre yanlış.")
    auth.limiter.succeeded(address)
    token, max_age = auth.sessions.issue(body.remember)
    response = JSONResponse({"ok": True})
    response.set_cookie(COOKIE_NAME, token, max_age=max_age, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https", path="/")
    return response


@router.post("/logout")
def logout() -> Response:
    response = JSONResponse({"ok": True})
    response.delete_cookie(COOKIE_NAME, path="/")
    return response
