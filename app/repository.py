"""Kayıtların saklandığı yer.

`CameraRepository` ve `ViewRepository` birer arayüzdür; şu anki uygulamaları JSON dosyası
(`JsonRepository` ortak kodu). İleride SQLite vb. gerekirse yalnızca yeni bir sınıf yazılır.
"""

from __future__ import annotations

import json
import os
import threading
from abc import ABC, abstractmethod
from dataclasses import asdict
from pathlib import Path
from typing import Any, Generic, Protocol, TypeVar

from app.domain import Camera, NotFoundError, View

T = TypeVar("T")


class CameraRepository(Protocol):
    def list(self) -> list[Camera]: ...
    def get(self, camera_id: str) -> Camera: ...
    def save(self, camera: Camera) -> None: ...  # ekler ya da günceller
    def delete(self, camera_id: str) -> None: ...


class ViewRepository(Protocol):
    def list(self) -> list[View]: ...
    def find(self, view_id: str) -> View | None: ...
    def get(self, view_id: str) -> View: ...
    def save(self, view: View) -> None: ...
    def delete(self, view_id: str) -> None: ...


class JsonRepository(ABC, Generic[T]):
    """Kayıtları eklenme sırasıyla tek bir JSON dosyasında tutar; dosyayı yarım bırakmadan yazar."""

    collection: str  # dosyadaki liste adı
    label: str  # hata mesajları için ("Kamera", "Görünüm")

    def __init__(self, path: Path):
        self._path = path
        self._lock = threading.Lock()

    @staticmethod
    @abstractmethod
    def _load(data: dict[str, Any]) -> T: ...

    def list(self) -> list[T]:
        with self._lock:
            return list(self._read().values())

    def find(self, item_id: str) -> T | None:
        with self._lock:
            return self._read().get(item_id)

    def get(self, item_id: str) -> T:
        item = self.find(item_id)
        if item is None:
            raise NotFoundError(f"{self.label} bulunamadı: {item_id}")
        return item

    def save(self, item: T) -> None:
        with self._lock:
            items = self._read()
            items[item.id] = item
            self._write(items)

    def delete(self, item_id: str) -> None:
        with self._lock:
            items = self._read()
            if items.pop(item_id, None) is None:
                raise NotFoundError(f"{self.label} bulunamadı: {item_id}")
            self._write(items)

    def _read(self) -> dict[str, T]:
        if not self._path.exists():
            return {}
        raw = json.loads(self._path.read_text(encoding="utf-8"))
        return {entry["id"]: self._load(entry) for entry in raw.get(self.collection, [])}

    def _write(self, items: dict[str, T]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        data = {self.collection: [asdict(item) for item in items.values()]}
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self._path)  # yarım yazılmış dosya kalmasın


class JsonCameraRepository(JsonRepository[Camera]):
    """Kameralar ve şifreleri. Dosya gizli tutulmalıdır."""

    collection, label = "cameras", "Kamera"

    @staticmethod
    def _load(data: dict[str, Any]) -> Camera:
        return Camera(**data)


class JsonViewRepository(JsonRepository[View]):
    collection, label = "views", "Görünüm"

    @staticmethod
    def _load(data: dict[str, Any]) -> View:
        return View(**data)
