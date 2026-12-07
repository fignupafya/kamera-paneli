"""Çoklu dil desteği (sunucu tarafı).

Kaynak dil Türkçedir: metinler kodda Türkçe yazılır, başka diller `app/translations/` altındaki
kataloglarda "Türkçe metin -> çeviri" olarak durur. Çeviri tek bir yerde, API cevabı tarayıcıya
giderken yapılır (`LocaleMiddleware`); kodun geri kalanı dil bilmez. Kataloğunda olmayan metin
olduğu gibi (Türkçe) kalır, hiçbir şey bozulmaz.

Değişken içeren metinler katalogda yer tutucuyla yazılır: "'{label}' alanı zorunlu." Yer tutucuya
denk gelen parça da (ör. alan adı) ayrıca çevrilir.
"""

from __future__ import annotations

import json
import locale
import re
from typing import Any

from app.translations.en import EN

SUPPORTED = ("tr", "en")
DEFAULT = "tr"

# Kullanıcı verisi taşıyan alanlar çevrilmez (ör. adı "Kamera" olan kamera "Camera" olmasın).
_KEEP = frozenset({"id", "name", "settings", "streams", "camera_ids", "kind", "value", "key", "default",
                   "visible_when"})
_PLACEHOLDER = re.compile(r"\{(\w+)\}")
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


class Catalog:
    def __init__(self, entries: dict[str, str]):
        self._exact = {k: v for k, v in entries.items() if not _PLACEHOLDER.search(k)}
        templates = [(k, v) for k, v in entries.items() if _PLACEHOLDER.search(k)]
        # En uzun sabit metne sahip şablon önce denenir (daha özel olan kazanır)
        templates.sort(key=lambda kv: len(_PLACEHOLDER.sub("", kv[0])), reverse=True)
        self._templates = [(self._compile(k), v) for k, v in templates]

    @staticmethod
    def _compile(template: str) -> re.Pattern:
        pattern, last, used = "", 0, set()
        for match in _PLACEHOLDER.finditer(template):
            name = match.group(1)
            pattern += re.escape(template[last:match.start()])
            pattern += f"(?P={name})" if name in used else f"(?P<{name}>.*?)"
            used.add(name)
            last = match.end()
        return re.compile(pattern + re.escape(template[last:]) + r"\Z", re.DOTALL)

    def translate(self, text: str) -> str:
        if text in self._exact:
            return self._exact[text]
        for pattern, target in self._templates:
            match = pattern.match(text)
            if match:
                return target.format(**{k: self._part(v) for k, v in match.groupdict().items()})
        if "\n" in text:  # satır satır birleştirilmiş mesajlar
            return "\n".join(self.translate(line) for line in text.split("\n"))
        sentences = _SENTENCE.split(text)  # birkaç cümleden kurulmuş mesajlar
        if len(sentences) > 1:
            return " ".join(self.translate(s) for s in sentences)
        return text

    def _part(self, value: str) -> str:
        translated = self.translate(value)
        if translated == value and ", " in value:  # "görüntü, döndürme" gibi listeler
            return ", ".join(self.translate(item) for item in value.split(", "))
        return translated


CATALOGS = {"en": Catalog(EN)}


def translate(text: str, language: str) -> str:
    catalog = CATALOGS.get(language)
    return catalog.translate(text) if catalog else text


def localize(data: Any, language: str, parent: str | None = None) -> Any:
    """JSON verisindeki etiket ve mesajları çevirir; kullanıcı verisine dokunmaz."""
    if language not in CATALOGS:
        return data
    if isinstance(data, str):
        return translate(data, language)
    if isinstance(data, list):
        return [localize(item, language, parent) for item in data]
    if isinstance(data, dict):
        result = {}
        system_view = data.get("id") == "all" and "camera_ids" in data  # "Tümü" görünümünün adı sistemindir
        for key, value in data.items():
            out_key = translate(key, language) if parent == "details" else key  # ör. bağlantı testi ayrıntıları
            if key in _KEEP and not (system_view and key == "name"):
                result[out_key] = value
            else:
                result[out_key] = localize(value, language, key)
        return result
    return data


def pick_language(header: str | None) -> str:
    """İstemcinin istediği dil: önce X-Lang, yoksa Accept-Language."""
    for part in (header or "").replace(";", ",").split(","):
        code = part.strip().lower()[:2]
        if code in SUPPORTED:
            return code
    return DEFAULT


def system_language(setting: str = "auto") -> str:
    """Komut satırı ve açılış mesajları için dil: PANEL_LANG, yoksa işletim sisteminin dili."""
    if setting in SUPPORTED:
        return setting
    name = (locale.getlocale()[0] or "").lower()
    return "tr" if name.startswith("tr") or "turkish" in name else "en"


class LocaleMiddleware:
    """İngilizce istenen /api JSON cevaplarını çevirir. Diğer cevaplara (video, dosya, sayfa) dokunmaz."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        language = pick_language(headers.get("x-lang") or headers.get("accept-language"))
        if language == DEFAULT:
            return await self.app(scope, receive, send)

        start: dict | None = None
        body = bytearray()

        async def capture(message):
            nonlocal start
            if message["type"] == "http.response.start":
                start = message
                content_type = dict(start.get("headers", [])).get(b"content-type", b"")
                if not content_type.startswith(b"application/json"):
                    start = None  # JSON değil: olduğu gibi geçir
                    await send(message)
                return
            if start is None:
                return await send(message)
            body.extend(message.get("body", b""))
            if message.get("more_body"):
                return
            payload = body
            try:
                payload = json.dumps(localize(json.loads(body), language), ensure_ascii=False).encode()
            except ValueError:
                pass
            headers_out = [(k, v) for k, v in start["headers"] if k != b"content-length"]
            headers_out.append((b"content-length", str(len(payload)).encode()))
            await send({**start, "headers": headers_out})
            await send({"type": "http.response.body", "body": bytes(payload)})

        await self.app(scope, receive, capture)
