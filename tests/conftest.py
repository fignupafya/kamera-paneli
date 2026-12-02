from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.repository import JsonCameraRepository, JsonViewRepository
from app.service import CameraService
from app.views import ViewService


class FakeStreamServer:
    """go2rtc yerine: uygulanan yayın tablosunu kaydeder."""

    available = True
    running = True
    api_port = 1984

    def __init__(self):
        self.applied: list[dict[str, str]] = []

    def apply(self, streams: dict[str, str]) -> None:
        self.applied.append(dict(streams))

    def stop(self) -> None:
        pass


@pytest.fixture(autouse=True)
def tapo_camera(monkeypatch):
    """Testlerde gerçek kameraya gidilmesin: Tapo doğrulaması bu sahte fonksiyondan geçer.

    `tapo_camera.reject = True` yapılırsa kamera şifreyi tanımıyormuş gibi davranır.
    """
    from app.domain import AuthenticationError

    class FakeCamera:
        def __init__(self):
            self.reject = False
            self.calls = 0

        def __call__(self, session):
            self.calls += 1
            if self.reject:
                raise AuthenticationError("Kamera bu TP-Link şifresini tanımıyor.")
            return {"model": "C520WS"}

    fake = FakeCamera()
    monkeypatch.setattr("app.adapters.tapo.device_info", fake)
    return fake


@pytest.fixture
def streams() -> FakeStreamServer:
    return FakeStreamServer()


@pytest.fixture
def repository(tmp_path) -> JsonCameraRepository:
    return JsonCameraRepository(tmp_path / "cameras.json")


@pytest.fixture
def service(repository, streams) -> CameraService:
    return CameraService(repository, streams)


@pytest.fixture
def view_repository(tmp_path) -> JsonViewRepository:
    return JsonViewRepository(tmp_path / "views.json")


@pytest.fixture
def views(view_repository, repository) -> ViewService:
    return ViewService(view_repository, repository)


@pytest.fixture
def client(repository, streams, view_repository):
    with TestClient(create_app(repository=repository, streams=streams, views=view_repository)) as c:
        yield c
