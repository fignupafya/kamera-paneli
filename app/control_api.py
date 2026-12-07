"""Simgenin arka plandaki paneli yönetmesi için uçlar: yeniden başlat ve kapat.

"Bilgisayar açılınca" modunda panel Görev Zamanlayıcı'nın başlattığı ayrı bir süreçtir; oturum açınca çıkan
simge onu kapatamaz (süreç başka oturumda). Simge bunun yerine panele bu uçlardan "kapan" ya da "yeniden
başla" der.

Güvenlik: yalnızca bu bilgisayardan gelen ve panelin her açılışta ürettiği gizli anahtarı bilen istekler
kabul edilir. Anahtar `%LOCALAPPDATA%\\kamera-paneli\\control-token` dosyasındadır; bu klasörü yalnızca
o Windows kullanıcısı okuyabilir. Panel şifresi gerekmez (simge şifreyi bilmez), ama tarayıcıdan ya da
başka cihazlardan bu uçlara ulaşılamaz.
"""

from __future__ import annotations

import hmac
import secrets
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

from app.auth_web import is_local

router = APIRouter(prefix="/api/control")

TOKEN_HEADER = "x-control-token"
TOKEN_FILE = "control-token"


def create_token(local_dir: Path) -> str:
    """Yeni anahtar üretir ve simgenin okuması için dosyaya yazar."""
    token = secrets.token_urlsafe(32)
    local_dir.mkdir(parents=True, exist_ok=True)
    (local_dir / TOKEN_FILE).write_text(token, encoding="utf-8")
    return token


def read_token(local_dir: Path) -> str | None:
    try:
        return (local_dir / TOKEN_FILE).read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def _require_control(request: Request) -> None:
    expected = request.app.state.control_token
    given = request.headers.get(TOKEN_HEADER, "")
    if not expected or not is_local(request) or not hmac.compare_digest(given, expected):
        raise HTTPException(403, "Bu işlem yalnızca paneli çalıştıran bilgisayardaki simgeden yapılabilir.")


@router.post("/restart")
def restart(request: Request) -> dict:
    _require_control(request)
    request.app.state.request_restart()
    return {"ok": True}


@router.post("/stop")
def stop(request: Request) -> dict:
    _require_control(request)
    request.app.state.request_stop()
    return {"ok": True}
