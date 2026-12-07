"""İsteğe bağlı panel şifresi: özet, oturum, deneme sınırı ve web koruması."""

import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.auth import COOKIE_NAME, LoginLimiter, Sessions, _set_env_value, hash_password, verify_password
from app.config import Settings
from app.main import create_app

PASSWORD = "dogru-sifre-123"


def fast_hash(password):
    return hash_password(password, iterations=1000)  # testler hızlı olsun


# ---------------------------------------------------------------- çekirdek

def test_password_hash_roundtrip_and_no_plaintext():
    stored = fast_hash(PASSWORD)
    assert PASSWORD not in stored and stored.startswith("pbkdf2_sha256$")
    assert verify_password(PASSWORD, stored)
    assert not verify_password("yanlis", stored)
    assert not verify_password(PASSWORD, "bozuk$veri")
    assert fast_hash(PASSWORD) != stored  # her seferinde farklı tuz


def test_sessions_sign_expire_and_die_when_password_changes(tmp_path):
    secret = tmp_path / "session.key"
    sessions = Sessions(fast_hash(PASSWORD), secret)
    token, max_age = sessions.issue()
    assert sessions.valid(token) and max_age == 400 * 24 * 3600  # çıkış yapılana dek (tarayıcı sınırı)
    assert not Sessions.needs_refresh(token)
    expires, signature = token.split(".")
    assert not sessions.valid(f"{int(expires) + 999}.{signature}")  # süre uzatılamaz
    assert not sessions.valid(f"{int(time.time()) - 1}.{signature}")
    assert not sessions.valid("sahte") and not sessions.valid(None)
    assert not Sessions(fast_hash("yeni-sifre-456"), secret).valid(token)  # şifre değişti
    assert Sessions(sessions._password_hash, secret).valid(token)  # yeniden başlatma oturumu düşürmez


def test_login_limiter_backs_off_and_resets():
    limiter = LoginLimiter(free=3, base_delay=30)
    for _ in range(2):
        limiter.failed("1.2.3.4")
    assert limiter.wait_seconds("1.2.3.4") == 0
    limiter.failed("1.2.3.4")
    assert 25 <= limiter.wait_seconds("1.2.3.4") <= 30
    assert limiter.wait_seconds("5.6.7.8") == 0  # başka adres etkilenmez
    limiter.succeeded("1.2.3.4")
    assert limiter.wait_seconds("1.2.3.4") == 0


def test_login_limiter_forgets_old_failures(monkeypatch):
    now = [1_000_000.0]
    monkeypatch.setattr("app.auth.time.time", lambda: now[0])
    limiter = LoginLimiter(free=3, base_delay=30, forget_after=3600)
    for address in ("1.2.3.4", "1.2.3.4", "9.9.9.9"):
        limiter.failed(address)
        now[0] += 7200  # yanlış denemeler zamana yayılmış
    limiter.failed("1.2.3.4")
    assert limiter.wait_seconds("1.2.3.4") == 0  # eski denemeler sayılmadı: kilit yok
    assert set(limiter._by_address) == {"1.2.3.4"}  # süresi geçen kayıtlar silindi
    limiter.failed("1.2.3.4")
    limiter.failed("1.2.3.4")
    assert limiter.wait_seconds("1.2.3.4") > 0  # art arda denemeler yine kilitler


def test_set_env_value_replaces_and_quotes(tmp_path):
    env = tmp_path / ".env"
    env.write_text("PORT=8080\nPANEL_PASSWORD_HASH='eski'\n", encoding="utf-8")
    _set_env_value(env, "PANEL_PASSWORD_HASH", "pbkdf2_sha256$1$a$b")
    assert env.read_text(encoding="utf-8") == "PORT=8080\nPANEL_PASSWORD_HASH='pbkdf2_sha256$1$a$b'\n"
    _set_env_value(env, "PANEL_PASSWORD_HASH", None)
    assert env.read_text(encoding="utf-8") == "PORT=8080\n"


# ---------------------------------------------------------------- web

@pytest.fixture
def secured(tmp_path, repository, streams, view_repository):
    settings = Settings(panel_password_hash=fast_hash(PASSWORD), data_dir=tmp_path)
    with TestClient(create_app(settings, repository=repository, streams=streams, views=view_repository)) as c:
        yield c


def test_without_password_everything_is_open(client):
    assert client.get("/api/auth/status").json() == {"enabled": False, "authenticated": True, "can_reset": False}
    assert client.get("/api/cameras").status_code == 200


def test_with_password_nothing_answers_before_login(secured):
    assert secured.get("/api/auth/status").json() == {"enabled": True, "authenticated": False, "can_reset": True}
    for path in ("/api/cameras", "/api/views", "/api/status", "/api/kinds", "/api/live/video-rtc.js"):
        response = secured.get(path)
        assert response.status_code == 401, path
        assert "detail" in response.json() and "cameras" not in response.text
    page = secured.get("/", follow_redirects=False)
    assert page.status_code == 303 and page.headers["location"] == "/login.html"
    assert secured.get("/js/main.js", follow_redirects=False).status_code == 303
    assert secured.post("/api/cameras", json={}).status_code == 401
    # giriş sayfası ve dosyaları açık
    for path in ("/login.html", "/style.css", "/js/login.js"):
        assert secured.get(path).status_code == 200, path


def test_login_cookie_access_and_logout(secured):
    assert secured.post("/api/auth/login", json={"password": "yanlis"}).status_code == 401
    response = secured.post("/api/auth/login", json={"password": PASSWORD})
    assert response.status_code == 200
    cookie = response.headers["set-cookie"]
    assert COOKIE_NAME in cookie and "HttpOnly" in cookie and "samesite=strict" in cookie.lower()
    assert f"Max-Age={400 * 24 * 3600}" in cookie  # tarayıcı kapanınca bitmez
    assert secured.get("/api/cameras").status_code == 200
    assert secured.get("/").status_code == 200
    assert secured.get("/api/auth/status").json()["authenticated"] is True
    secured.post("/api/auth/logout")
    assert secured.get("/api/cameras").status_code == 401


def test_session_is_renewed_while_the_panel_is_used(secured, monkeypatch):
    # Oturum çıkışa dek sürsün: eskiyen çerez panel kullanıldıkça yenilenir
    secured.post("/api/auth/login", json={"password": PASSWORD})
    assert "set-cookie" not in secured.get("/api/cameras").headers  # yeni çerez: yenilemeye gerek yok
    later = time.time() + 2 * 24 * 3600
    monkeypatch.setattr(time, "time", lambda: later)
    response = secured.get("/api/cameras")
    assert response.status_code == 200 and COOKIE_NAME in response.headers["set-cookie"]
    assert f"Max-Age={400 * 24 * 3600}" in response.headers["set-cookie"]


def test_forged_cookie_is_rejected(secured):
    secured.cookies.set(COOKIE_NAME, f"{int(time.time()) + 3600}.sahte-imza")
    assert secured.get("/api/cameras").status_code == 401


def test_too_many_wrong_passwords_are_throttled(secured):
    for _ in range(5):
        assert secured.post("/api/auth/login", json={"password": "yanlis"}).status_code == 401
    blocked = secured.post("/api/auth/login", json={"password": PASSWORD})  # doğru şifre bile beklemeli
    assert blocked.status_code == 429 and "saniye" in blocked.json()["detail"]


def test_live_socket_requires_login(secured):
    with pytest.raises(WebSocketDisconnect) as closed:
        with secured.websocket_connect("/api/live/ws?src=bahce"):
            pass
    assert closed.value.code == 4401


def test_live_socket_only_serves_known_streams_and_same_origin(client):
    with pytest.raises(WebSocketDisconnect) as closed:
        with client.websocket_connect("/api/live/ws?src=rtsp://baska-bir-yer/x"):
            pass
    assert closed.value.code == 4404
    with pytest.raises(WebSocketDisconnect) as closed:
        with client.websocket_connect("/api/live/ws?src=x", headers={"origin": "http://kotu-site.example"}):
            pass
    assert closed.value.code == 4403


def test_forgotten_password_is_reset_only_on_the_panel_computer(secured):
    # Başka cihazdan / vekil sunucudan (ör. Tailscale) gelen istek sıfırlayamaz ve seçeneği görmez
    remote = {"X-Forwarded-For": "100.64.0.5"}
    assert secured.get("/api/auth/status", headers=remote).json()["can_reset"] is False
    assert secured.post("/api/auth/reset", json={"new": "yepyeni-sifre-1"}, headers=remote).status_code == 403
    assert secured.post("/api/auth/reset", json={"new": "kisa"}).status_code == 400
    # Panelin bilgisayarından: yeni şifre hemen geçerli, oturum açılır, eski şifre artık çalışmaz
    response = secured.post("/api/auth/reset", json={"new": "yepyeni-sifre-1"})
    assert response.status_code == 200 and secured.get("/api/cameras").status_code == 200
    secured.cookies.clear()
    assert secured.post("/api/auth/login", json={"password": PASSWORD}).status_code == 401
    assert secured.post("/api/auth/login", json={"password": "yepyeni-sifre-1"}).status_code == 200
