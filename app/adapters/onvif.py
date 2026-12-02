"""ONVIF destekleyen herhangi bir IP kamera (Hikvision, Dahua, Reolink, Tapo, Uniview ...).

Kullanıcı yalnızca IP, port ve kullanıcı adı/şifre girer. Kaydederken kameraya bağlanılır ve
yayın adresleri, döndürülebilirlik ve görüntü ayarı desteği kameradan öğrenilir.
"""

from __future__ import annotations

from typing import Any, Mapping
from urllib.parse import urlsplit, urlunsplit

from app.adapters.base import CameraAdapter, Field, credentials
from app.domain import AuthenticationError, CheckResult, DeviceError, StreamQuality, UnsupportedError, ValidationError
from app.integrations.onvif import OnvifClient, OnvifControls

# Kaydederken kameradan öğrenilip ayarlara eklenen anahtarlar (formda sorulmaz)
DISCOVERED = ("stream_main", "stream_sub", "profile", "video_source", "ptz")

PORT_HELP = "Çoğu kamerada 80; Tapo'da 2020, bazı DVR'larda 8899 ya da 8000."


class OnvifAdapter(CameraAdapter):
    kind = "onvif"
    label = "ONVIF kamera (çoğu marka: döndürme, konumlar)"
    fields = (
        Field("host", "IP adresi"),
        Field("port", "ONVIF portu", type="number", default=80, help=PORT_HELP),
        Field("username", "Kullanıcı adı", required=False),
        Field("password", "Şifre", type="password", required=False),
    )

    def client(self, settings: Mapping[str, Any]) -> OnvifClient:
        return OnvifClient(settings["host"], settings["port"], settings.get("username", ""), settings.get("password", ""))

    def validate(self, settings: Mapping[str, Any]) -> dict[str, Any]:
        clean = super().validate(settings)
        # Daha önce öğrenilenler kalsın (doğrulamadan geçmeyen anahtarlar normalde atılır)
        clean.update({k: settings[k] for k in DISCOVERED if k in settings})
        return clean

    def discover(self, settings: dict[str, Any]) -> dict[str, Any]:
        client = self.client(settings)
        try:
            profiles = sorted(client.profiles(), key=lambda p: p.width * p.height, reverse=True)
            if not profiles:
                raise ValidationError("ONVIF: kamerada görüntü profili bulunamadı.")
            main, sub = profiles[0], profiles[-1]
            discovered = {
                "stream_main": _without_credentials(client.stream_uri(main.token)),
                "stream_sub": _without_credentials(client.stream_uri(sub.token)) if sub is not main else "",
                "profile": main.token,
                "video_source": main.video_source or "",
                "ptz": any(p.ptz for p in profiles) and "ptz" in client.services(),
            }
        except AuthenticationError as e:
            raise ValidationError(str(e)) from e
        except (DeviceError, UnsupportedError) as e:
            raise ValidationError(f"Kameraya ONVIF ile bağlanılamadı: {e}") from e
        return {**settings, **discovered}

    def stream_sources(self, settings: Mapping[str, Any]) -> dict[StreamQuality, str]:
        auth = credentials(settings.get("username", ""), settings.get("password", ""))
        sources = {}
        if settings.get("stream_main"):
            sources[StreamQuality.HD] = _with_credentials(settings["stream_main"], auth)
        if settings.get("stream_sub"):
            sources[StreamQuality.SD] = _with_credentials(settings["stream_sub"], auth)
        return sources

    def check(self, settings: Mapping[str, Any]) -> CheckResult:
        client = self.client(settings)
        try:
            info = client.device_info()
            services = client.services()
        except (DeviceError, UnsupportedError) as e:
            return CheckResult(False, str(e))
        found = [name for key, name in (("media", "görüntü"), ("ptz", "döndürme"), ("imaging", "görüntü ayarları")) if key in services]
        return CheckResult(True, f"ONVIF bağlantısı tamam. Desteklenenler: {', '.join(found) or 'yok'}.", info)

    def controls(self, settings: Mapping[str, Any]) -> OnvifControls | None:
        if not settings.get("profile"):
            return None
        return OnvifControls(self.client(settings), settings["profile"], settings.get("video_source") or None,
                             bool(settings.get("ptz")))


def _without_credentials(uri: str) -> str:
    """Kameranın verdiği adresteki kullanıcı bilgisini atar (şifre ayrı saklanır)."""
    parts = urlsplit(uri)
    host = parts.hostname or ""
    netloc = f"{host}:{parts.port}" if parts.port else host
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def _with_credentials(uri: str, auth: str) -> str:
    parts = urlsplit(uri)
    return urlunsplit((parts.scheme, auth + parts.netloc, parts.path, parts.query, parts.fragment))
