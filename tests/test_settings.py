"""Ayarlar ekranı: şifre, ağ/port, otomatik başlatma. İşletim sistemi yerine sahte nesne kullanılır."""

import pytest
from fastapi.testclient import TestClient

from app.auth import COOKIE_NAME, hash_password
from app.config import Settings
from app.main import create_app
from app.system import SystemActionError

PASSWORD = "dogru-sifre-123"


class FakeSystem:
    supported = True
    interactive = True
    can_elevate = True

    def __init__(self):
        self.mode = "off"
        self.task = False
        self.busy_ports = {9999}
        self.firewall_calls = []
        self.fail = None

    def lan_addresses(self):
        return ["192.168.1.20"]

    def autostart_mode(self):
        return self.mode

    def boot_task_exists(self):
        return self.task

    def port_available(self, port, lan):
        return port not in self.busy_ports

    def ensure_firewall(self, port, may_prompt=True):
        self.firewall_calls.append((port, may_prompt))
        return "ok" if may_prompt else "skipped"

    def set_autostart(self, mode):
        if self.fail:
            raise SystemActionError(self.fail)
        installed = mode == "boot" and self.interactive  # gerçekte: görev yönetici onayıyla kuruldu
        self.mode = mode
        return installed


def make_client(tmp_path, repository, streams, view_repository, password=None, host="127.0.0.1", client=("127.0.0.1", 5000)):
    env = tmp_path / ".env"
    settings = Settings(panel_password_hash=hash_password(password, iterations=1000) if password else "",
                        data_dir=tmp_path, env_file=env, host=host, port=8080)
    system = FakeSystem()
    app = create_app(settings, repository=repository, streams=streams, views=view_repository, system=system)
    test_client = TestClient(app, client=client)
    return test_client, app, system, env


@pytest.fixture
def local(tmp_path, repository, streams, view_repository):
    c, app, system, env = make_client(tmp_path, repository, streams, view_repository)
    with c:
        yield c, app, system, env


@pytest.fixture
def secured(tmp_path, repository, streams, view_repository):
    c, app, system, env = make_client(tmp_path, repository, streams, view_repository, password=PASSWORD)
    with c:
        assert c.post("/api/auth/login", json={"password": PASSWORD}).status_code == 200
        yield c, app, system, env


def test_settings_overview(local):
    c, _, _, _ = local
    s = c.get("/api/settings").json()
    assert s["port"] == 8080 and s["lan_access"] is False and s["password_enabled"] is False
    assert s["addresses"] == ["192.168.1.20"] and s["autostart"] == "off" and s["can_edit"] and s["local"]


def test_without_password_only_this_computer_may_change_settings(tmp_path, repository, streams, view_repository):
    c, _, _, env = make_client(tmp_path, repository, streams, view_repository, host="0.0.0.0",
                               client=("192.168.1.50", 5000))
    with c:
        assert c.get("/api/settings").json()["can_edit"] is False
        assert c.post("/api/settings/password", json={"new": "12345678"}).status_code == 403
        assert c.put("/api/settings/network", json={"port": 8081, "lan_access": False}).status_code == 403
        assert c.put("/api/settings/autostart", json={"mode": "logon"}).status_code == 403
    assert not env.exists()


def test_proxied_requests_do_not_count_as_local(local):
    c, _, _, _ = local
    assert c.get("/api/settings", headers={"X-Forwarded-For": "100.64.0.5"}).json()["local"] is False


def test_set_password_takes_effect_immediately_and_keeps_this_browser_signed_in(local):
    c, app, _, env = local
    assert c.post("/api/settings/password", json={"new": "kisa"}).status_code == 400
    response = c.post("/api/settings/password", json={"new": PASSWORD})
    assert response.status_code == 200 and COOKIE_NAME in response.cookies
    assert "PANEL_PASSWORD_HASH=" in env.read_text() and PASSWORD not in env.read_text()
    assert app.state.auth.enabled
    assert c.get("/api/cameras").status_code == 200  # bu tarayıcı girişli kaldı
    c.cookies.clear()
    assert c.get("/api/cameras").status_code == 401  # başkası giremez


def test_changing_password_needs_current_one_and_signs_out_others(secured, tmp_path):
    c, app, _, env = secured
    other = TestClient(app)
    other.cookies.update(c.cookies)
    assert c.post("/api/settings/password", json={"current": "yanlis", "new": "yeni-sifre-456"}).status_code == 400
    assert c.post("/api/settings/password", json={"new": "yeni-sifre-456"}).status_code == 400
    assert c.post("/api/settings/password", json={"current": PASSWORD, "new": "yeni-sifre-456"}).status_code == 200
    assert c.get("/api/cameras").status_code == 200
    assert other.get("/api/cameras").status_code == 401  # eski çerezli oturum kapandı


def test_wrong_current_password_is_throttled(secured):
    c, _, _, _ = secured
    for _ in range(5):
        c.post("/api/settings/password/off", json={"current": "yanlis"})
    assert c.post("/api/settings/password/off", json={"current": PASSWORD}).status_code == 429


def test_remove_password(secured):
    c, app, _, env = secured
    assert c.post("/api/settings/password/off", json={"current": "yanlis"}).status_code == 400
    assert c.post("/api/settings/password/off", json={"current": PASSWORD}).status_code == 200
    assert not app.state.auth.enabled and "PANEL_PASSWORD_HASH" not in env.read_text()


def test_password_cannot_be_removed_while_open_to_network(tmp_path, repository, streams, view_repository):
    c, _, _, _ = make_client(tmp_path, repository, streams, view_repository, password=PASSWORD, host="0.0.0.0")
    with c:
        c.post("/api/auth/login", json={"password": PASSWORD})
        assert c.post("/api/settings/password/off", json={"current": PASSWORD}).status_code == 400


def test_network_needs_password_and_valid_free_port(local):
    c, app, _, env = local
    assert c.put("/api/settings/network", json={"port": 8080, "lan_access": True}).status_code == 400  # şifre yok
    assert c.put("/api/settings/network", json={"port": 80, "lan_access": False}).status_code == 422
    assert c.put("/api/settings/network", json={"port": 8555, "lan_access": False}).status_code == 400
    assert c.put("/api/settings/network", json={"port": 9999, "lan_access": False}).status_code == 400
    assert c.put("/api/settings/network", json={"port": 8080, "lan_access": False}).json()["restarting"] is False
    assert not app.state.restart_requested and not env.exists()


def test_network_change_writes_env_adds_firewall_and_restarts(secured):
    c, app, system, env = secured
    result = c.put("/api/settings/network", json={"port": 8081, "lan_access": True}).json()
    assert result == {"restarting": True, "port": 8081, "firewall": "ok"}
    text = env.read_text()
    assert "PORT='8081'" in text and "HOST='0.0.0.0'" in text
    assert system.firewall_calls == [(8081, True)] and app.state.restart_requested


def test_autostart_modes(local):
    c, _, system, _ = local
    assert c.put("/api/settings/autostart", json={"mode": "yok"}).status_code == 422
    assert c.put("/api/settings/autostart", json={"mode": "logon"}).json() == {"autostart": "logon"}
    system.fail = "Yönetici onayı verilmedi; değişiklik yapılmadı."
    response = c.put("/api/settings/autostart", json={"mode": "boot"}, headers={"X-Lang": "en"})
    assert response.status_code == 400 and response.json()["detail"] == \
        "Administrator approval was not given; nothing was changed."


def test_boot_autostart_hands_the_panel_over_to_the_task(local):
    # Kurulum betiği bu panelin alt sürecidir, paneli kapatamaz: panel kendisi kapanır (simge de onunla)
    c, app, _, _ = local
    assert c.put("/api/settings/autostart", json={"mode": "logon"}).json() == {"autostart": "logon"}
    assert not app.state.handover_requested
    assert c.put("/api/settings/autostart", json={"mode": "boot"}).json() == {"autostart": "boot", "handover": True}
    assert app.state.handover_requested


def test_boot_autostart_needs_someone_at_the_computer(secured):
    c, _, system, _ = secured
    response = c.put("/api/settings/autostart", json={"mode": "boot"}, headers={"X-Forwarded-For": "100.64.0.5"})
    assert response.status_code == 400 and system.mode == "off"
    system.task, system.interactive = True, False  # görev kurulu ve panel görevle çalışıyor: yönetici gerekmez
    response = c.put("/api/settings/autostart", json={"mode": "boot"}, headers={"X-Forwarded-For": "100.64.0.5"})
    assert response.status_code == 200


def test_control_endpoints_need_the_icon_token_and_this_computer(tmp_path, repository, streams, view_repository):
    # Simge arka plandaki paneli bu uçlarla kapatır / yeniden başlatır: şifre değil, anahtar gerekir
    settings = Settings(panel_password_hash=hash_password(PASSWORD, iterations=1000), data_dir=tmp_path,
                        env_file=tmp_path / ".env")
    app = create_app(settings, repository=repository, streams=streams, views=view_repository,
                     system=FakeSystem(), control_token="anahtar-123")
    with TestClient(app) as c:
        assert c.post("/api/control/stop").status_code == 403  # anahtarsız
        assert c.post("/api/control/stop", headers={"X-Control-Token": "yanlis"}).status_code == 403
        remote = {"X-Control-Token": "anahtar-123", "X-Forwarded-For": "100.64.0.5"}
        assert c.post("/api/control/stop", headers=remote).status_code == 403  # başka cihazdan
        assert not app.state.stop_requested
        ok = {"X-Control-Token": "anahtar-123"}
        assert c.post("/api/control/restart", headers=ok).status_code == 200 and app.state.restart_requested
        assert c.post("/api/control/stop", headers=ok).status_code == 200 and app.state.stop_requested


def test_control_endpoints_are_off_without_a_token(local):
    c, app, _, _ = local
    assert c.post("/api/control/stop", headers={"X-Control-Token": ""}).status_code == 403
