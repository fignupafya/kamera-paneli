"""Bildirim alanı simgesi: simge çizimi ve metinler (gerçek simge açılmaz)."""

import pytest

pytest.importorskip("PIL")

from app.tray import TrayApp, icon_image, panel_answers  # noqa: E402


def test_icon_is_drawn_at_any_size():
    for size in (16, 64, 256):
        image = icon_image(size)
        assert image.size == (size, size) and image.mode == "RGBA"


def test_tray_texts_follow_language_and_port(monkeypatch, tmp_path):
    from app.config import Settings

    monkeypatch.setenv("PANEL_LANG", "en")
    monkeypatch.setenv("PORT", "8123")
    app = TrayApp(Settings(env_file=tmp_path / ".env"))
    assert app.url == "http://localhost:8123"
    assert app.say("Paneli aç") == "Open panel" and app.say("Paneli kapat") == "Quit panel"
    (tmp_path / ".env").write_text("PORT='8124'\n")  # Ayarlar'dan değişen port hemen kullanılır
    assert app.url == "http://localhost:8124"


def test_tray_quits_when_the_panel_hands_over_to_the_boot_task(tmp_path):
    import subprocess
    import sys

    from app.config import Settings
    from app.system import HANDOVER_EXIT

    app = TrayApp(Settings(env_file=tmp_path / ".env"))
    app.process = subprocess.Popen([sys.executable, "-c", f"raise SystemExit({HANDOVER_EXIT})"])
    app._watch(app.process)  # yeniden başlatmaz, simgeyle birlikte kapanır
    assert app.quitting and app.process is None


def test_panel_answers_is_false_when_nothing_listens():
    assert panel_answers(9, timeout=0.2) is False


def test_icon_attached_to_background_panel_offers_firewall_permission(tmp_path, monkeypatch):
    # "Bilgisayar açılınca" modunda simge kendi panelini açmaz; ağ erişimi açık ama güvenlik duvarı
    # bu portu geçirmiyorsa (ör. port arka plandayken değişti) bunu bildirip izin seçeneğini açar.
    from app.config import Settings

    (tmp_path / ".env").write_text("PORT='5252'\nHOST='0.0.0.0'\n")
    app = TrayApp(Settings(env_file=tmp_path / ".env"))
    app.attached = True
    notes = []
    monkeypatch.setattr(app, "_notify", notes.append)
    monkeypatch.setattr(app.system, "firewall_allows", lambda port: port != 5252)
    app.check_background_panel()
    assert app.firewall_missing and len(notes) == 1
    app.check_background_panel()  # aynı uyarı tekrar tekrar gösterilmez
    assert len(notes) == 1
    (tmp_path / ".env").write_text("PORT='5252'\nHOST='127.0.0.1'\n")  # ağ erişimi kapalıysa sorun yok
    app.check_background_panel()
    assert not app.firewall_missing
