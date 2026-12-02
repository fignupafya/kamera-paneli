"""Uygulamanın temel veri tipleri. Hiçbir dış katmana (web, dosya, go2rtc, marka) bağımlı değildir."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class StreamQuality(str, Enum):
    HD = "hd"  # ana yayın: tek kamerayı büyük izleme
    SD = "sd"  # alt yayın: ızgaradaki küçük kutular (yoksa HD kullanılır)


@dataclass
class Camera:
    id: str  # aynı zamanda yayın adının temeli; harf, rakam ve '-'
    name: str
    kind: str  # hangi adapter'ın kullanılacağı ("tapo", "rtsp")
    settings: dict[str, Any] = field(default_factory=dict)

    def stream_name(self, quality: StreamQuality) -> str:
        return self.id if quality is StreamQuality.HD else f"{self.id}_{quality.value}"


@dataclass
class View:
    """Kullanıcının oluşturduğu kamera düzeni: hangi kameralar, hangi sırayla, kaç sütunda."""

    id: str
    name: str
    camera_ids: list[str] = field(default_factory=list)
    columns: int = 0  # 0: ekran genişliğine göre otomatik


@dataclass(frozen=True)
class CheckResult:
    """Bağlantı testinin sonucu."""

    ok: bool
    message: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Recording:
    """Kameranın kendi hafızasındaki (SD kart) bir kayıt parçası. Zamanlar UTC epoch saniyesi."""

    start: int
    end: int

    @property
    def duration(self) -> int:
        return self.end - self.start


class ValidationError(ValueError):
    """Kullanıcının girdiği bilgiler geçersiz."""


class NotFoundError(LookupError):
    """İstenen kamera ya da kayıt yok."""


class UnsupportedError(Exception):
    """Bu kamera bu özelliği desteklemiyor."""


class DeviceError(Exception):
    """Kameraya ulaşılamadı ya da kamera isteği reddetti. Mesaj kullanıcıya gösterilir."""


class AuthenticationError(DeviceError):
    """Kamera şifreyi kabul etmedi ya da hatalı denemeler yüzünden girişi kilitledi."""

    def __init__(self, message: str, retry_after: int | None = None):
        super().__init__(message)
        self.retry_after = retry_after  # kilitliyse kameranın bildirdiği bekleme süresi (saniye)


def slugify(text: str) -> str:
    """'Bahçe Kamerası' -> 'bahce-kamerasi'."""
    text = text.translate(str.maketrans("ıİ", "iI"))
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    return slug or "kamera"
