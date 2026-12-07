"""Panel şifresinin web tarafı: koruma katmanı ve giriş/çıkış uçları.

Şifre tanımlıysa giriş yapılmamış hiçbir istek uygulamaya ulaşmaz: API 401 döner, sayfalar giriş
ekranına yönlenir, WebSocket (canlı görüntü) bağlantısı kapatılır. Yalnızca giriş sayfası ve onun
dosyaları açıktır.

Şifre unutulursa panelin çalıştığı bilgisayardan giriş ekranında yeni şifre belirlenebilir (/api/auth/reset).
O bilgisayarı kullanan biri `.env` dosyasını zaten değiştirebileceği için bu yeni bir yetki vermez;
başka cihazlardan ya da vekil sunucudan (ör. Tailscale) gelen isteklerde bu yol kapalıdır.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from http.cookies import SimpleCookie

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import BaseModel

from app.auth import COOKIE_NAME, LoginLimiter, Sessions, _set_env_value, hash_password, verify_password

MIN_PASSWORD = 8

PUBLIC_PATHS = frozenset({
    "/login.html", "/style.css", "/js/login.js", "/js/i18n.js", "/js/i18n-en.js", "/favicon.ico",
    "/api/auth/login", "/api/auth/status", "/api/auth/reset",
    "/api/control/restart", "/api/control/stop",  # kendi anahtarıyla korunur (control_api)
})


def is_local(request: Request) -> bool:
    """İstek bu bilgisayardan mı geliyor? (Vekil sunucudan geçen istekler sayılmaz.)"""
    host = request.client.host if request.client else ""
    forwarded = any(h in request.headers for h in ("x-forwarded-for", "forwarded", "tailscale-user-login"))
    return host in ("127.0.0.1", "::1", "localhost", "testclient") and not forwarded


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
            token = _cookie(headers.get("cookie"), COOKIE_NAME)
            if scope["type"] == "http" and Sessions.needs_refresh(token):
                send = self._refreshing(send, secure=scope.get("scheme") == "https")
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            return await send({"type": "websocket.close", "code": 4401})
        if scope["path"].startswith("/api/"):
            response: Response = JSONResponse({"detail": "Giriş yapmanız gerekiyor."}, status_code=401)
        else:
            response = RedirectResponse("/login.html", status_code=303)
        await response(scope, receive, send)

    def _refreshing(self, send, secure: bool):
        """Yanıta yeni oturum çerezi ekler: panel kullanıldıkça oturum süresi baştan başlar."""
        token, max_age = self.auth.sessions.issue()
        cookie = f"{COOKIE_NAME}={token}; Max-Age={max_age}; Path=/; HttpOnly; SameSite=Strict"
        if secure:
            cookie += "; Secure"

        async def wrapped(message):
            if message["type"] == "http.response.start":
                message = {**message, "headers": [*message.get("headers", []),
                                                  (b"set-cookie", cookie.encode("latin-1"))]}
            await send(message)

        return wrapped


# ---------------------------------------------------------------- giriş / çıkış

router = APIRouter(prefix="/api/auth")


class LoginIn(BaseModel):
    password: str
    remember: bool = False  # eski sayfalardan gelebilir; artık yok sayılır (oturum çıkışa dek sürer)


def _auth(request: Request) -> AuthState:
    return request.app.state.auth


@router.get("/status")
def status(request: Request) -> dict:
    auth = _auth(request)
    return {"enabled": auth.enabled, "authenticated": auth.allows(request.headers.get("cookie")),
            "can_reset": auth.enabled and is_local(request)}


def issue_cookie(response: Response, request: Request, auth: AuthState) -> None:
    token, max_age = auth.sessions.issue()
    response.set_cookie(COOKIE_NAME, token, max_age=max_age, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https", path="/")


def replace_password(request: Request, auth: AuthState, password: str) -> None:
    """Yeni şifreyi .env'e yazar ve hemen geçerli kılar; eski oturumların hepsi kapanır."""
    if len(password) < MIN_PASSWORD:
        raise HTTPException(400, f"Şifre en az {MIN_PASSWORD} karakter olmalı.")
    settings = request.app.state.settings
    new_hash = hash_password(password)
    _set_env_value(settings.env_file, "PANEL_PASSWORD_HASH", new_hash)
    auth.password_hash = new_hash
    auth.sessions = Sessions(new_hash, settings.session_secret_file)


class ResetIn(BaseModel):
    new: str


@router.post("/reset")
def reset(body: ResetIn, request: Request) -> Response:
    """Şifremi unuttum: yalnızca panelin çalıştığı bilgisayardan yeni şifre belirlenir."""
    auth = _auth(request)
    if not auth.enabled:
        raise HTTPException(400, "Panel şifresi tanımlı değil.")
    if not is_local(request):
        raise HTTPException(403, "Şifre yalnızca panelin çalıştığı bilgisayardan sıfırlanabilir.")
    replace_password(request, auth, body.new)
    response = JSONResponse({"ok": True})
    issue_cookie(response, request, auth)
    return response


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
    response = JSONResponse({"ok": True})
    issue_cookie(response, request, auth)
    return response


@router.post("/logout")
def logout() -> Response:
    response = JSONResponse({"ok": True})
    response.delete_cookie(COOKIE_NAME, path="/")
    return response
