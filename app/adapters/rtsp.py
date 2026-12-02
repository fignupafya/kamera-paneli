"""RTSP kameralar: hazır şablonlardan biri (XMeye, Tapo, Hikvision ...) ya da elle yazılan adres.

Yeni bir marka şablonu eklemek için `TEMPLATES` listesine bir satır eklemek yeterlidir.
Şablondaki yer tutucular: {auth} (kodlanmış 'kullanici:sifre@'), {host}, {port},
{username}, {password} (kodlanmamış; adresin yol kısmında isteyen cihazlar için), {channel}.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping
from urllib.parse import urlsplit

from app.adapters.base import CameraAdapter, Field, credentials
from app.domain import StreamQuality


@dataclass(frozen=True)
class RtspTemplate:
    key: str
    label: str
    main: str
    sub: str | None = None
    uses_channel: bool = False


CUSTOM = "custom"

TEMPLATES: tuple[RtspTemplate, ...] = (
    RtspTemplate(
        "xmeye", "XMeye / NetSurveillance kayıt cihazı (DVR/NVR)",
        "rtsp://{host}:{port}/user={username}&password={password}&channel={channel}&stream=0.sdp?real_stream",
        "rtsp://{host}:{port}/user={username}&password={password}&channel={channel}&stream=1.sdp?real_stream",
        uses_channel=True,
    ),
    RtspTemplate("tapo", "TP-Link Tapo (Kamera Hesabı ile RTSP)",
                 "rtsp://{auth}{host}:{port}/stream1", "rtsp://{auth}{host}:{port}/stream2"),
    RtspTemplate(
        "hikvision", "Hikvision / HiLook / EZVIZ",
        "rtsp://{auth}{host}:{port}/Streaming/Channels/{channel}01",
        "rtsp://{auth}{host}:{port}/Streaming/Channels/{channel}02",
        uses_channel=True,
    ),
    RtspTemplate(
        "dahua", "Dahua / Imou / Amcrest",
        "rtsp://{auth}{host}:{port}/cam/realmonitor?channel={channel}&subtype=0",
        "rtsp://{auth}{host}:{port}/cam/realmonitor?channel={channel}&subtype=1",
        uses_channel=True,
    ),
)
_BY_KEY = {t.key: t for t in TEMPLATES}
_DEVICE = tuple(_BY_KEY)  # adres yerine IP/kullanıcı/şifre soran şablonlar
_WITH_CHANNEL = tuple(t.key for t in TEMPLATES if t.uses_channel)


class RtspAdapter(CameraAdapter):
    kind = "rtsp"
    label = "RTSP kamera (yalnızca görüntü)"
    fields = (
        Field("template", "Adres şablonu", type="select", default=CUSTOM,
              options=((CUSTOM, "Adresi kendim yazacağım"),) + tuple((t.key, t.label) for t in TEMPLATES),
              help="Cihazınızın markası listedeyse seçin; RTSP adresi IP, kullanıcı ve şifreden otomatik kurulur."),
        Field("url", "RTSP adresi", type="password", visible_when={"template": (CUSTOM,)},
              help="Örn. rtsp://kullanici:sifre@192.168.1.50:554/stream1 (şifre içerebileceği için gizli tutulur)"),
        Field("sd_url", "Düşük çözünürlüklü adres (isteğe bağlı)", type="password", required=False,
              visible_when={"template": (CUSTOM,)}, help="Izgaradaki küçük görüntü için; boşsa ana adres kullanılır."),
        Field("host", "IP adresi", visible_when={"template": _DEVICE}),
        Field("port", "RTSP portu", type="number", default=554, visible_when={"template": _DEVICE}),
        Field("username", "Kullanıcı adı", required=False, visible_when={"template": _DEVICE}),
        Field("password", "Şifre", type="password", required=False, visible_when={"template": _DEVICE}),
        Field("channel", "Kanal", type="number", default=1, visible_when={"template": _WITH_CHANNEL},
              help="Kayıt cihazındaki kamera numarası (tek kameralarda 1)."),
    )

    def stream_sources(self, settings: Mapping[str, Any]) -> dict[StreamQuality, str]:
        if settings.get("template", CUSTOM) == CUSTOM:
            sources = {StreamQuality.HD: settings["url"]}
            if settings.get("sd_url"):
                sources[StreamQuality.SD] = settings["sd_url"]
            return sources

        template = _BY_KEY[settings["template"]]
        values = {
            "auth": credentials(settings.get("username", ""), settings.get("password", "")),
            "host": settings["host"], "port": settings["port"], "channel": settings.get("channel") or 1,
            "username": settings.get("username", ""), "password": settings.get("password", ""),
        }
        sources = {StreamQuality.HD: template.main.format(**values)}
        if template.sub:
            sources[StreamQuality.SD] = template.sub.format(**values)
        return sources

    def endpoint(self, settings: Mapping[str, Any]) -> tuple[str, int]:
        if settings.get("template", CUSTOM) == CUSTOM:
            parts = urlsplit(settings["url"])
            return parts.hostname or "", parts.port or 554
        return super().endpoint(settings)
