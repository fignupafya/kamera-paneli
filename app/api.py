"""HTTP API. Yalnızca isteği çözer, `CameraService`'i çağırır ve cevabı biçimlendirir."""

from __future__ import annotations

import inspect
from dataclasses import asdict
from datetime import date
from functools import wraps
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.adapters import all_adapters
from app.domain import DeviceError, NotFoundError, Recording, UnsupportedError, ValidationError
from app.recording_cache import COMPATIBLE, ORIGINAL, RecordingCache
from app.service import CameraService
from app.views import ViewService

router = APIRouter(prefix="/api")

MAX_RECORDING_SECONDS = 3 * 60 * 60


# ---------------------------------------------------------------- yardımcılar

class CameraIn(BaseModel):
    name: str
    kind: str
    settings: dict[str, Any] = Field(default_factory=dict)


class DraftIn(BaseModel):
    kind: str
    settings: dict[str, Any] = Field(default_factory=dict)
    camera_id: str | None = None  # düzenlenen kamera: boş şifreler kayıtlı olandan alınır


class ViewIn(BaseModel):
    name: str = ""
    camera_ids: list[str] = Field(default_factory=list)
    columns: int = 0


class ValueIn(BaseModel):
    value: Any


class MoveIn(BaseModel):
    dx: int = Field(ge=-90, le=90)
    dy: int = Field(ge=-90, le=90)


class PresetIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)


def get_service(request: Request) -> CameraService:
    return request.app.state.service


def get_cache(request: Request) -> RecordingCache:
    return request.app.state.recording_cache


def get_views(request: Request) -> ViewService:
    return request.app.state.views


_ERRORS = ((NotFoundError, 404), (ValidationError, 422), (UnsupportedError, 400), (DeviceError, 502))


def _to_http(error: Exception) -> HTTPException:
    for kind, status in _ERRORS:
        if isinstance(error, kind):
            return HTTPException(status, str(error))
    raise error


def handles_errors(func):
    """Alan hatalarını HTTP hata kodlarına çevirir (404, 422, 400, 502). Sync ve async uçlarda çalışır."""
    known = tuple(kind for kind, _ in _ERRORS)
    if inspect.iscoroutinefunction(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except known as e:
                raise _to_http(e) from None
        return async_wrapper

    @wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except known as e:
            raise _to_http(e) from None
    return wrapper


def _result(result) -> dict[str, Any]:
    return {"ok": result.ok, "message": result.message, "details": result.details}


# ---------------------------------------------------------------- genel

@router.get("/status")
def status(request: Request) -> dict[str, Any]:
    streams = request.app.state.streams
    return {"go2rtc_port": streams.api_port, "go2rtc_available": streams.available, "go2rtc_running": streams.running}


@router.get("/kinds")
def kinds() -> list[dict[str, Any]]:
    return [adapter.describe() for adapter in all_adapters()]


@router.post("/check")
@handles_errors
def check_draft(body: DraftIn, service: CameraService = Depends(get_service)) -> dict[str, Any]:
    return _result(service.check_draft(body.kind, body.settings, body.camera_id))


# ---------------------------------------------------------------- kameralar

@router.get("/cameras")
def list_cameras(service: CameraService = Depends(get_service)) -> list[dict[str, Any]]:
    return [service.public_view(c) for c in service.list()]


@router.post("/cameras", status_code=201)
@handles_errors
def create_camera(body: CameraIn, service: CameraService = Depends(get_service)) -> dict[str, Any]:
    return service.public_view(service.create(body.name, body.kind, body.settings))


@router.put("/cameras/{camera_id}")
@handles_errors
def update_camera(camera_id: str, body: CameraIn, service: CameraService = Depends(get_service)) -> dict[str, Any]:
    return service.public_view(service.update(camera_id, body.name, body.kind, body.settings))


@router.delete("/cameras/{camera_id}", status_code=204)
@handles_errors
def delete_camera(camera_id: str, service: CameraService = Depends(get_service)) -> None:
    service.delete(camera_id)


@router.post("/cameras/{camera_id}/check")
@handles_errors
def check_camera(camera_id: str, service: CameraService = Depends(get_service)) -> dict[str, Any]:
    return _result(service.check(camera_id))


# ---------------------------------------------------------------- görünümler

@router.get("/views")
def list_views(views: ViewService = Depends(get_views)) -> list[dict[str, Any]]:
    return [asdict(v) for v in views.list()]


@router.post("/views", status_code=201)
@handles_errors
def create_view(body: ViewIn, views: ViewService = Depends(get_views)) -> dict[str, Any]:
    return asdict(views.create(body.name, body.camera_ids, body.columns))


@router.put("/views/{view_id}")
@handles_errors
def update_view(view_id: str, body: ViewIn, views: ViewService = Depends(get_views)) -> dict[str, Any]:
    return asdict(views.update(view_id, body.name, body.camera_ids, body.columns))


@router.delete("/views/{view_id}", status_code=204)
@handles_errors
def delete_view(view_id: str, views: ViewService = Depends(get_views)) -> None:
    views.delete(view_id)


# ---------------------------------------------------------------- kontroller

@router.get("/cameras/{camera_id}/controls")
@handles_errors
def control_state(camera_id: str, service: CameraService = Depends(get_service)) -> dict[str, Any]:
    return service.controls(camera_id).state().to_dict()


@router.put("/cameras/{camera_id}/controls/{key}", status_code=204)
@handles_errors
def set_control(camera_id: str, key: str, body: ValueIn, service: CameraService = Depends(get_service)) -> None:
    service.controls(camera_id).set(key, body.value)


@router.post("/cameras/{camera_id}/actions/{key}", status_code=204)
@handles_errors
def run_action(camera_id: str, key: str, service: CameraService = Depends(get_service)) -> None:
    service.controls(camera_id).run(key)


@router.post("/cameras/{camera_id}/move", status_code=204)
@handles_errors
def move(camera_id: str, body: MoveIn, service: CameraService = Depends(get_service)) -> None:
    service.controls(camera_id).move(body.dx, body.dy)


@router.post("/cameras/{camera_id}/presets", status_code=204)
@handles_errors
def save_preset(camera_id: str, body: PresetIn, service: CameraService = Depends(get_service)) -> None:
    service.controls(camera_id).save_preset(body.name.strip())


@router.post("/cameras/{camera_id}/presets/{preset_id}/goto", status_code=204)
@handles_errors
def goto_preset(camera_id: str, preset_id: str, service: CameraService = Depends(get_service)) -> None:
    service.controls(camera_id).goto_preset(preset_id)


@router.delete("/cameras/{camera_id}/presets/{preset_id}", status_code=204)
@handles_errors
def delete_preset(camera_id: str, preset_id: str, service: CameraService = Depends(get_service)) -> None:
    service.controls(camera_id).delete_preset(preset_id)


# ---------------------------------------------------------------- kayıtlar (kameranın hafızası)

@router.get("/cameras/{camera_id}/recordings/days")
@handles_errors
def recording_days(camera_id: str, service: CameraService = Depends(get_service)) -> list[str]:
    return [d.isoformat() for d in service.recordings(camera_id).days()]


@router.get("/cameras/{camera_id}/recordings")
@handles_errors
def recordings_of_day(camera_id: str, day: date, service: CameraService = Depends(get_service)) -> list[dict[str, int]]:
    return [{"start": r.start, "end": r.end, "duration": r.duration} for r in service.recordings(camera_id).recordings(day)]


@router.get("/cameras/{camera_id}/recordings/{start}-{end}.mp4")
@handles_errors
async def recording_video(camera_id: str, start: int, end: int, uyumlu: bool = False,
                          service: CameraService = Depends(get_service),
                          cache: RecordingCache = Depends(get_cache)) -> FileResponse:
    """?uyumlu=1: her tarayıcıda çalışan 720p kopya (oynatıcı donma fark ederse ister)."""
    if not 0 < end - start <= MAX_RECORDING_SECONDS:
        raise ValidationError("Geçersiz kayıt aralığı.")
    variant = COMPATIBLE if uyumlu else ORIGINAL
    path = await cache.get(camera_id, Recording(start, end), service.recordings(camera_id), variant)
    return FileResponse(path, media_type="video/mp4")
