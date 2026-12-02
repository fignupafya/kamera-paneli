"""Desteklenen kamera türleri. Yeni bir tür eklemek için adapter'ı yazıp `_ADAPTERS` listesine ekleyin."""

from __future__ import annotations

from app.adapters.base import CameraAdapter, Field
from app.adapters.onvif import OnvifAdapter
from app.adapters.rtsp import RtspAdapter
from app.adapters.tapo import TapoAdapter
from app.domain import ValidationError

_ADAPTERS: dict[str, CameraAdapter] = {a.kind: a for a in (TapoAdapter(), OnvifAdapter(), RtspAdapter())}


def get_adapter(kind: str) -> CameraAdapter:
    try:
        return _ADAPTERS[kind]
    except KeyError:
        raise ValidationError(f"Bilinmeyen kamera türü: {kind!r}") from None


def all_adapters() -> list[CameraAdapter]:
    return list(_ADAPTERS.values())


__all__ = ["CameraAdapter", "Field", "get_adapter", "all_adapters"]
