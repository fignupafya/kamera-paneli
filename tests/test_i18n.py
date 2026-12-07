import re

import pytest

from app.i18n import Catalog, localize, pick_language, translate
from app.integrations import onvif, tapo

TURKISH = re.compile("[çğıöşüÇĞİÖŞÜ]")
EN = {"X-Lang": "en"}


def strings(data):
    if isinstance(data, str):
        yield data
    elif isinstance(data, list):
        for item in data:
            yield from strings(item)
    elif isinstance(data, dict):
        for value in data.values():
            yield from strings(value)


def test_catalog_exact_template_lines_and_sentences():
    catalog = Catalog({
        "Kaydedildi.": "Saved.",
        "'{label}' alanı zorunlu.": "'{label}' is required.",
        "Şifre": "Password",
        "Desteklenmiyor: {items}.": "Not supported: {items}.",
        "Görüntü": "Image",
        "döndürme": "pan/tilt",
    })
    assert catalog.translate("Kaydedildi.") == "Saved."
    assert catalog.translate("'Şifre' alanı zorunlu.") == "'Password' is required."  # parça da çevrilir
    assert catalog.translate("Desteklenmiyor: Görüntü, döndürme.") == "Not supported: Image, pan/tilt."
    assert catalog.translate("Kaydedildi.\n'Şifre' alanı zorunlu.") == "Saved.\n'Password' is required."
    assert catalog.translate("Kaydedildi. Kaydedildi.") == "Saved. Saved."
    assert catalog.translate("Bilinmeyen metin") == "Bilinmeyen metin"  # çevirisi yoksa olduğu gibi


def test_localize_keeps_user_data():
    data = {"id": "c1", "name": "Görüntü", "label": "Görüntü", "settings": {"host": "Görüntü"},
            "options": [{"value": "Görüntü", "label": "Görüntü"}]}
    out = localize(data, "en")
    assert out["name"] == "Görüntü" and out["settings"] == {"host": "Görüntü"}
    assert out["label"] != "Görüntü" and out["options"][0] == {"value": "Görüntü", "label": out["label"]}
    assert localize(data, "tr") is data


@pytest.mark.parametrize("header, expected", [
    ("en", "en"), ("tr", "tr"), ("en-US,en;q=0.9", "en"), ("de-DE,tr;q=0.5", "tr"), (None, "tr"), ("fr", "tr"),
])
def test_pick_language(header, expected):
    assert pick_language(header) == expected


def test_every_camera_setting_and_action_is_translated():
    texts = {s.label for s in tapo.SETTINGS} | {s.group for s in tapo.SETTINGS}
    texts |= {label for s in tapo.SETTINGS for _, label in s.options or ()}
    texts |= {a.label for a in tapo.ACTIONS} | {a.confirm for a in tapo.ACTIONS if a.confirm}
    texts |= {label for _, label in getattr(onvif, "DAY_NIGHT", ())} | {"Komutlar", "Kamerayı yeniden başlat"}
    missing = {text for text in texts if TURKISH.search(translate(text, "en")) or translate(text, "en") == text}
    assert not missing


def test_api_speaks_english_when_asked(client):
    kinds = client.get("/api/kinds", headers=EN).json()
    assert {k["kind"] for k in kinds} == {"tapo", "onvif", "rtsp"}  # anahtarlar değişmez
    untranslated = [s for s in strings([{k: v for k, v in kind.items() if k != "kind"} for kind in kinds])
                    if TURKISH.search(s)]
    assert not untranslated
    assert "TP-Link Tapo" in client.get("/api/kinds").text  # varsayılan Türkçe
    assert "tüm özellikler" in client.get("/api/kinds").text


def test_errors_and_system_view_in_english_user_names_untouched(client):
    error = client.post("/api/cameras", json={"name": "x", "kind": "tapo", "settings": {}}, headers=EN).json()
    assert not TURKISH.search(str(error["detail"]))
    client.post("/api/cameras", json={"name": "Bahçe", "kind": "rtsp",
                                      "settings": {"template": "custom", "url": "rtsp://127.0.0.1/x"}})
    assert client.get("/api/cameras", headers=EN).json()[0]["name"] == "Bahçe"
    views = client.get("/api/views", headers=EN).json()
    all_view = next(v for v in views if v["id"] == "all")
    assert not TURKISH.search(all_view["name"])


def test_language_affects_only_json_and_keeps_content_length(client):
    response = client.get("/api/kinds", headers=EN)
    assert int(response.headers["content-length"]) == len(response.content)
    page = client.get("/", headers=EN)
    assert "<title>Kameralar</title>" in page.text  # sayfa tarayıcıda çevrilir
    # güncellemeden sonra eski (çevirisiz) JavaScript önbellekten gelmesin
    assert client.get("/js/i18n.js").headers["cache-control"] == "no-cache"


def test_frontend_dictionary_covers_ui_texts():
    """Arayüzde t() ile ya da HTML'de geçen her Türkçe metnin İngilizcesi olmalı."""
    import html
    from pathlib import Path

    web = Path(__file__).resolve().parent.parent / "web"
    call = re.compile(r"""\bt\(\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')""")
    keys = set()
    for file in (web / "js").glob("*.js"):
        keys |= {eval(m.group(1)) for m in call.finditer(file.read_text(encoding="utf-8"))}
    for file in (web / "index.html", web / "login.html"):
        text = re.sub(r"<!--.*?-->", "", file.read_text(encoding="utf-8"), flags=re.S)
        keys |= {html.unescape(m.group(1).strip()) for m in re.finditer(r">([^<>]+)<", text)
                 if TURKISH.search(m.group(1)) or re.search(r"[A-Za-z]{2}", m.group(1))}
        keys |= set(re.findall(r'(?:title|placeholder|aria-label)="([^"]+)"', text))
    dictionary = (web / "js" / "i18n-en.js").read_text(encoding="utf-8")
    have = {eval(m.group(1)) for m in re.finditer(r"""^\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'):""", dictionary, re.M)}
    assert not sorted(keys - have)


def test_login_page_language_files_are_public(tmp_path, repository, streams, view_repository):
    from fastapi.testclient import TestClient

    from app.auth import hash_password
    from app.config import Settings
    from app.main import create_app

    settings = Settings(panel_password_hash=hash_password("x-123456", iterations=1000), data_dir=tmp_path)
    with TestClient(create_app(settings, repository=repository, streams=streams, views=view_repository)) as c:
        for path in ("/js/i18n.js", "/js/i18n-en.js"):
            assert c.get(path).status_code == 200
        assert not TURKISH.search(c.get("/api/cameras", headers=EN).json()["detail"])
