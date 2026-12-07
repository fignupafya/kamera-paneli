"""Ayarlar ekranının uçları: panel şifresi, ev ağından erişim, port, otomatik başlatma.

Değişiklikler `.env` dosyasına yazılır. Şifre hemen geçerli olur; ağ ayarları (adres/port) için panel
kendini birkaç saniyede yeniden başlatır (süreç kapanmaz).

Güvenlik:
  * Şifre varken buraya yalnızca giriş yapmış kişi ulaşır (AuthGuard). Şifreyi değiştirmek ya da
    kaldırmak için mevcut şifre ayrıca sorulur (açık unutulmuş bir oturum yetmesin).
  * Şifre yokken ayarlar yalnızca panelin çalıştığı bilgisayardan değiştirilebilir.
  * Ev ağına açmak için önce şifre konmalıdır; ağa açıkken şifre kaldırılamaz.
"""

from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.auth import COOKIE_NAME, SESSION_SECONDS, Sessions, _set_env_value, hash_password, verify_password
from app.auth_web import AuthState, _cookie
from app.system import AUTOSTART_MODES, SystemActionError, SystemIntegration

router = APIRouter(prefix="/api/settings")

MIN_PASSWORD = 8
RESERVED_PORTS = {1984, 8554, 8555}  # go2rtc


def is_local(request: Request) -> bool:
    """İstek bu bilgisayardan mı geliyor? (Vekil sunucudan geçen istekler sayılmaz.)"""
    host = request.client.host if request.client else ""
    forwarded = any(h in request.headers for h in ("x-forwarded-for", "forwarded", "tailscale-user-login"))
    return host in ("127.0.0.1", "::1", "localhost", "testclient") and not forwarded


def _auth(request: Request) -> AuthState:
    return request.app.state.auth


def _system(request: Request) -> SystemIntegration:
    return request.app.state.system


def _require_editor(request: Request) -> None:
    if not _auth(request).enabled and not is_local(request):
        raise HTTPException(403, "Panel şifresi yokken ayarlar yalnızca panelin çalıştığı bilgisayardan "
                                 "değiştirilebilir.")


def _check_current_password(request: Request, password: str | None) -> None:
    auth = _auth(request)
    address = request.client.host if request.client else "?"
    wait = auth.limiter.wait_seconds(address)
    if wait:
        raise HTTPException(429, f"Çok fazla yanlış deneme. {wait} saniye sonra tekrar deneyin.")
    if not verify_password(password or "", auth.password_hash):
        auth.limiter.failed(address)
        raise HTTPException(400, "Mevcut şifre yanlış.")  # 401 değil: arayüz giriş sayfasına atmasın
    auth.limiter.succeeded(address)


@router.get("")
def get_settings(request: Request) -> dict:
    settings, system, auth = request.app.state.settings, _system(request), _auth(request)
    local = is_local(request)
    return {
        "port": settings.port,
        "lan_access": settings.lan_access,
        "password_enabled": auth.enabled,
        "addresses": system.lan_addresses(),
        "autostart": system.autostart_mode(),
        "autostart_supported": system.supported,
        "can_elevate": system.can_elevate and local,
        "background": system.supported and not system.interactive,  # açılışta görevle başlamış
        "local": local,
        "can_edit": auth.enabled or local,
        "min_password": MIN_PASSWORD,
    }


# ---------------------------------------------------------------- şifre

class PasswordIn(BaseModel):
    current: str | None = None
    new: str = Field(min_length=1, max_length=256)


class PasswordOffIn(BaseModel):
    current: str


@router.post("/password")
def set_password(body: PasswordIn, request: Request) -> JSONResponse:
    _require_editor(request)
    auth, settings = _auth(request), request.app.state.settings
    if auth.enabled:
        _check_current_password(request, body.current)
    if len(body.new) < MIN_PASSWORD:
        raise HTTPException(400, f"Şifre en az {MIN_PASSWORD} karakter olmalı.")
    remember = _remaining_session(request) > SESSION_SECONDS  # "beni hatırla" ile girilmişse öyle kalsın
    new_hash = hash_password(body.new)
    _set_env_value(settings.env_file, "PANEL_PASSWORD_HASH", new_hash)
    auth.password_hash = new_hash  # hemen geçerli; eski oturumların hepsi kapanır
    auth.sessions = Sessions(new_hash, settings.session_secret_file)
    token, max_age = auth.sessions.issue(remember)
    response = JSONResponse({"ok": True, "message": "Şifre kaydedildi. Diğer cihazlardaki oturumlar kapandı."})
    response.set_cookie(COOKIE_NAME, token, max_age=max_age, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https", path="/")
    return response


@router.post("/password/off")
def remove_password(body: PasswordOffIn, request: Request) -> JSONResponse:
    auth, settings = _auth(request), request.app.state.settings
    if not auth.enabled:
        return JSONResponse({"ok": True})
    _check_current_password(request, body.current)
    if settings.lan_access:
        raise HTTPException(400, "Panel ev ağına açıkken şifre kaldırılamaz. Önce diğer cihazlardan erişimi kapatın.")
    _set_env_value(settings.env_file, "PANEL_PASSWORD_HASH", None)
    auth.password_hash = ""
    auth.sessions = None
    response = JSONResponse({"ok": True, "message": "Panel şifresi kaldırıldı."})
    response.delete_cookie(COOKIE_NAME, path="/")
    return response


def _remaining_session(request: Request) -> float:
    token = _cookie(request.headers.get("cookie"), COOKIE_NAME) or ""
    expires = token.split(".", 1)[0]
    return int(expires) - time.time() if expires.isdigit() else 0


# ---------------------------------------------------------------- ağ

class NetworkIn(BaseModel):
    port: int = Field(ge=1024, le=65535)
    lan_access: bool


@router.put("/network")
async def set_network(body: NetworkIn, request: Request) -> dict:
    _require_editor(request)
    settings, system, auth = request.app.state.settings, _system(request), _auth(request)
    if body.lan_access and not auth.enabled:
        raise HTTPException(400, "Diğer cihazlardan erişim için önce panel şifresi belirleyin.")
    if body.port in RESERVED_PORTS:
        raise HTTPException(400, f"{body.port} portunu canlı görüntü sunucusu kullanıyor; başka bir port seçin.")
    changed_port = body.port != settings.port
    if changed_port and not system.port_available(body.port, body.lan_access):
        raise HTTPException(400, f"{body.port} portu başka bir program tarafından kullanılıyor.")
    if body.port == settings.port and body.lan_access == settings.lan_access:
        return {"restarting": False, "port": settings.port, "firewall": "ok"}
    firewall = "ok"
    if body.lan_access:
        try:  # gerekirse burada Windows onay penceresi çıkar (yalnızca güvenlik duvarı kuralı için)
            firewall = await asyncio.to_thread(system.ensure_firewall, body.port, is_local(request))
        except SystemActionError as error:
            firewall = str(error)
    _set_env_value(settings.env_file, "PORT", str(body.port))
    _set_env_value(settings.env_file, "HOST", "0.0.0.0" if body.lan_access else "127.0.0.1")
    request.app.state.request_restart()
    return {"restarting": True, "port": body.port, "firewall": firewall}


# ---------------------------------------------------------------- otomatik başlatma

class AutostartIn(BaseModel):
    mode: str


@router.put("/autostart")
async def set_autostart(body: AutostartIn, request: Request) -> dict:
    _require_editor(request)
    system = _system(request)
    if body.mode not in AUTOSTART_MODES:
        raise HTTPException(422, "Bilinmeyen otomatik başlatma seçeneği.")
    needs_admin = body.mode == "boot" and not (system.boot_task_exists() and not system.interactive)
    if needs_admin and not is_local(request):
        raise HTTPException(400, "Bu seçenek yönetici onayı ister; panelin çalıştığı bilgisayardan açın.")
    try:
        handover = await asyncio.to_thread(system.set_autostart, body.mode)
    except SystemActionError as error:
        raise HTTPException(400, str(error)) from error
    if handover:  # görev kuruldu: bu panel (ve simgesi) kapanır, görevin başlattığı panel aynı portta açılır
        request.app.state.request_handover()
        return {"autostart": "boot", "handover": True}
    return {"autostart": system.autostart_mode()}
