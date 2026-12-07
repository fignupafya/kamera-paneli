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


def test_panel_answers_is_false_when_nothing_listens():
    assert panel_answers(9, timeout=0.2) is False
