"""Kameraların canlı yayın dışındaki yetenekleri için ortak arayüzler.

Bir kamera türü (adapter) bu yetenekleri destekliyorsa ilgili nesneyi döndürür;
web katmanı ve arayüz markayı bilmeden yalnızca bu arayüzlerle çalışır.
  * ControlPanel   : ayarlar (aç/kapa, seçim), komutlar, döndürme (PTZ), hazır konumlar
  * RecordingSource: kameranın kendi hafızasındaki (SD kart) kayıtlar
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Literal, Protocol

from app.domain import Recording

ControlType = Literal["toggle", "choice", "range", "action"]

# Arayüzde ayarlar bu gruplar altında, bu sırayla gösterilir.
GROUPS = ("Görüntü", "Işık", "Ses", "Algılama", "Bildirim", "Komutlar")


@dataclass(frozen=True)
class Control:
    key: str
    label: str
    type: ControlType
    value: Any = None  # toggle: bool, choice: seçili değer, range: sayı, action: kullanılmaz
    options: tuple[tuple[str, str], ...] = ()  # choice: (değer, etiket)
    confirm: str = ""  # action: doluysa arayüz çalıştırmadan önce bu soruyu sorar
    group: str = "Görüntü"
    min: int = 0  # range
    max: int = 100  # range
    step: int = 1  # range

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["options"] = [{"value": v, "label": label} for v, label in self.options]
        return data


@dataclass(frozen=True)
class Preset:
    id: str
    name: str


@dataclass
class ControlState:
    controls: list[Control] = field(default_factory=list)
    ptz: bool = False
    presets: list[Preset] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "controls": [c.to_dict() for c in self.controls],
            "ptz": self.ptz,
            "presets": [asdict(p) for p in self.presets],
        }


class ControlPanel(Protocol):
    def state(self) -> ControlState: ...
    def set(self, key: str, value: Any) -> None: ...
    def run(self, key: str) -> None: ...
    def move(self, dx: int, dy: int) -> None: ...
    def goto_preset(self, preset_id: str) -> None: ...
    def save_preset(self, name: str) -> None: ...
    def delete_preset(self, preset_id: str) -> None: ...


class RecordingSource(Protocol):
    def days(self) -> list[date]: ...
    def recordings(self, day: date) -> list[Recording]: ...
    async def fetch(self, recording: Recording, destination: Path) -> None: ...
