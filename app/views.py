"""Görünümler: kameraların ızgarada hangi gruplar halinde, hangi sırayla, kaç sütunda gösterileceği.

"Tümü" özel bir görünümdür: silinemez, her kamera onda bulunur (yeni kameralar sona eklenir),
yalnızca sırası ve sütun sayısı değiştirilebilir. Diğer görünümleri kullanıcı oluşturur.
Silinen kameralar görünümlerden kendiliğinden düşer.
"""

from __future__ import annotations

from app.domain import View, ValidationError, slugify
from app.repository import CameraRepository, ViewRepository

ALL_VIEW_ID = "all"
ALL_VIEW_NAME = "Tümü"
MAX_COLUMNS = 4


class ViewService:
    def __init__(self, views: ViewRepository, cameras: CameraRepository):
        self._views = views
        self._cameras = cameras

    def list(self) -> list[View]:
        custom = [self._clean(v) for v in self._views.list() if v.id != ALL_VIEW_ID]
        return [self._all_view(), *custom]

    def get(self, view_id: str) -> View:
        return self._all_view() if view_id == ALL_VIEW_ID else self._clean(self._views.get(view_id))

    def create(self, name: str, camera_ids: list[str], columns: int = 0) -> View:
        name = _clean_name(name)
        view = View(self._unique_id(name), name, self._existing(camera_ids), _clean_columns(columns))
        self._views.save(view)
        return view

    def update(self, view_id: str, name: str, camera_ids: list[str], columns: int = 0) -> View:
        if view_id == ALL_VIEW_ID:
            view = View(ALL_VIEW_ID, ALL_VIEW_NAME, self._with_all_cameras(camera_ids), _clean_columns(columns))
        else:
            self._views.get(view_id)  # yoksa NotFoundError
            view = View(view_id, _clean_name(name), self._existing(camera_ids), _clean_columns(columns))
        self._views.save(view)
        return view

    def delete(self, view_id: str) -> None:
        if view_id == ALL_VIEW_ID:
            raise ValidationError(f'"{ALL_VIEW_NAME}" görünümü silinemez.')
        self._views.delete(view_id)

    # ----- yardımcılar

    def _all_view(self) -> View:
        stored = self._views.find(ALL_VIEW_ID)
        order = stored.camera_ids if stored else []
        return View(ALL_VIEW_ID, ALL_VIEW_NAME, self._with_all_cameras(order), stored.columns if stored else 0)

    def _clean(self, view: View) -> View:
        return View(view.id, view.name, self._existing(view.camera_ids), view.columns)

    def _existing(self, camera_ids: list[str]) -> list[str]:
        """Var olan kameralar, verilen sırayla, tekrarsız."""
        known = {c.id for c in self._cameras.list()}
        return list(dict.fromkeys(i for i in camera_ids if i in known))

    def _with_all_cameras(self, order: list[str]) -> list[str]:
        """Verilen sıra + sırada olmayan kameralar (ada göre) sonda."""
        ordered = self._existing(order)
        rest = sorted((c for c in self._cameras.list() if c.id not in ordered), key=lambda c: c.name.casefold())
        return ordered + [c.id for c in rest]

    def _unique_id(self, name: str) -> str:
        taken = {v.id for v in self._views.list()} | {ALL_VIEW_ID}
        base = slugify(name)
        candidate, n = base, 2
        while candidate in taken:
            candidate, n = f"{base}-{n}", n + 1
        return candidate


def _clean_name(name: str) -> str:
    name = (name or "").strip()
    if not name:
        raise ValidationError("Görünüm adı boş olamaz.")
    if len(name) > 40:
        raise ValidationError("Görünüm adı en fazla 40 karakter olabilir.")
    return name


def _clean_columns(columns: int) -> int:
    if not 0 <= int(columns) <= MAX_COLUMNS:
        raise ValidationError(f"Sütun sayısı 0 (otomatik) ile {MAX_COLUMNS} arasında olmalı.")
    return int(columns)
