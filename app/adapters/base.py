"""Kamera türlerinin (adapter) ortak arayüzü.

Her tür şunları bilir:
  * kamerayı eklerken hangi bilgilerin sorulacağını (`fields`),
  * bu bilgilerden canlı yayın adreslerini nasıl kuracağını (`stream_sources`),
  * bağlantının nasıl test edileceğini (`check`),
  * varsa ek yeteneklerini (`controls`, `recordings`; bkz. app/capabilities.py).

Uygulamanın geri kalanı markaları tanımaz; yalnızca bu arayüzle konuşur.
"""

from __future__ import annotations

import socket
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, ClassVar, Mapping
from urllib.parse import quote

from app.capabilities import ControlPanel, RecordingSource
from app.domain import CheckResult, StreamQuality, ValidationError


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    type: str = "text"  # "text" | "password" | "number" | "select"
    required: bool = True
    default: Any = None
    help: str = ""
    options: tuple[tuple[str, str], ...] = ()  # select: (değer, etiket)
    # Alan yalnızca başka bir alan belirli değerlerdeyken geçerli/görünür: {"template": ("xmeye", ...)}
    visible_when: Mapping[str, tuple[str, ...]] | None = None
    advanced: bool = False  # formda "Gelişmiş" bölümünde katlı gösterilir

    @property
    def secret(self) -> bool:
        return self.type == "password"

    def applies_to(self, values: Mapping[str, Any]) -> bool:
        if not self.visible_when:
            return True
        return all(str(values.get(k)) in allowed for k, allowed in self.visible_when.items())

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key, "label": self.label, "type": self.type, "required": self.required,
            "default": self.default, "help": self.help, "secret": self.secret,
            "options": [{"value": v, "label": label} for v, label in self.options],
            "visible_when": {k: list(v) for k, v in (self.visible_when or {}).items()},
            "advanced": self.advanced,
        }


class CameraAdapter(ABC):
    kind: ClassVar[str]
    label: ClassVar[str]
    fields: ClassVar[tuple[Field, ...]]

    @abstractmethod
    def stream_sources(self, settings: Mapping[str, Any]) -> dict[StreamQuality, str]:
        """Kalite -> go2rtc'nin anlayacağı kaynak adresi. Yayın kurulamıyorsa boş."""

    def endpoint(self, settings: Mapping[str, Any]) -> tuple[str, int]:
        """Bağlantı testinde denenecek (host, port)."""
        return settings["host"], int(settings["port"])

    def check(self, settings: Mapping[str, Any]) -> CheckResult:
        host, port = self.endpoint(settings)
        if port_is_open(host, port):
            return CheckResult(True, f"{host}:{port} erişilebilir.")
        return CheckResult(False, f"{host}:{port} adresine bağlanılamadı (cihaz kapalı, IP değişmiş ya da port kapalı).")

    def discover(self, settings: dict[str, Any]) -> dict[str, Any]:
        """Kaydederken kameradan öğrenilip ayarlara eklenecek bilgiler (ör. ONVIF yayın adresleri)."""
        return settings

    def verify(self, settings: Mapping[str, Any]) -> None:
        """Kaydetmeden önce kamerayla doğrulama. Bilgiler kesin olarak yanlışsa ValidationError verir.

        Örn. Tapo'da yanlış şifre kaydedilirse canlı yayın sunucusu sürekli dener ve kamera kilitlenir.
        """

    def supports_talk(self, settings: Mapping[str, Any]) -> bool:
        """Canlı yayın üzerinden kameraya ses gönderilebiliyor mu (iki yönlü ses)."""
        return False

    def controls(self, settings: Mapping[str, Any]) -> ControlPanel | None:
        return None

    def recordings(self, settings: Mapping[str, Any]) -> RecordingSource | None:
        return None

    # ----- ortak yardımcılar

    @property
    def secret_keys(self) -> frozenset[str]:
        return frozenset(f.key for f in self.fields if f.secret)

    def validate(self, settings: Mapping[str, Any]) -> dict[str, Any]:
        """Bilinmeyen alanları atar, varsayılanları uygular, geçerli alanların zorunluluğunu ve tipini denetler."""
        values = {f.key: settings.get(f.key) for f in self.fields}
        for f in self.fields:  # seçim alanlarının varsayılanı görünürlüğü belirler
            if values[f.key] in (None, ""):
                values[f.key] = f.default
        clean: dict[str, Any] = {}
        for f in self.fields:
            value = values[f.key]
            if not f.applies_to(values):
                continue
            if value is None or value == "":
                if f.required:
                    raise ValidationError(f"'{f.label}' alanı zorunlu.")
                clean[f.key] = None if f.type == "number" else ""
                continue
            if f.type == "number":
                try:
                    value = int(value)
                except (TypeError, ValueError):
                    raise ValidationError(f"'{f.label}' bir sayı olmalı.") from None
            elif f.type == "select":
                value = str(value)
                if value not in {v for v, _ in f.options}:
                    raise ValidationError(f"'{f.label}' için geçersiz seçim: {value}")
            else:
                value = str(value).strip()
            clean[f.key] = value
        return clean

    def describe(self) -> dict[str, Any]:
        return {"kind": self.kind, "label": self.label, "fields": [f.to_dict() for f in self.fields]}


def credentials(username: str = "", password: str = "") -> str:
    """'kullanici:sifre@' (özel karakterler kodlanmış) ya da boş."""
    if not username:
        return ""
    auth = quote(username, safe="")
    if password:
        auth += ":" + quote(password, safe="")
    return auth + "@"


def rtsp_url(host: str, port: int, path: str, username: str = "", password: str = "") -> str:
    return f"rtsp://{credentials(username, password)}{host}:{port}/{path.lstrip('/')}"


def port_is_open(host: str, port: int, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False
