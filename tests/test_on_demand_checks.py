"""Kameralara yalnızca biri izlerken gidilmesi ve yayın sırasında şifre değişirse kilitlenmenin önlenmesi."""

import asyncio
import json
from collections import Counter

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import live_proxy
from app.main import _watch, create_app

TAPO = {"host": "192.168.1.103", "cloud_password": "dogru"}


def _age(service, camera_id, seconds):
    service._verified_at[camera_id] -= seconds  # zamanı ileri sarmak yerine son doğrulamayı geriye çek


def test_nobody_watching_means_no_camera_requests(repository, streams, view_repository, service, tapo_camera):
    service.create("Bahçe", "tapo", TAPO)
    calls = tapo_camera.calls
    with TestClient(create_app(repository=repository, streams=streams, views=view_repository)) as client:
        client.get("/api/cameras")  # panel açık, liste görülüyor ama yayın izlenmiyor
    assert tapo_camera.calls == calls
    service.sync_streams()
    assert tapo_camera.calls == calls


def test_check_before_watching_is_cached(service, tapo_camera):
    camera = service.create("Bahçe", "tapo", TAPO)
    calls = tapo_camera.calls
    assert service.ensure_valid(camera.id) is None  # az önce kaydedilirken doğrulandı
    assert tapo_camera.calls == calls
    _age(service, camera.id, 120)
    assert service.ensure_valid(camera.id) is None
    assert service.ensure_valid(camera.id) is None
    assert tapo_camera.calls == calls + 1


def test_dropped_stream_is_rechecked_before_reconnecting_but_not_too_often(service, streams, tapo_camera):
    camera = service.create("Bahçe", "tapo", TAPO)
    _age(service, camera.id, 30)
    tapo_camera.reject = True  # şifre yayın sürerken değişti
    service.mark_stale(camera.id)  # go2rtc bağlantısı koptu
    assert "tanımıyor" in service.ensure_valid(camera.id)
    assert camera.id not in streams.applied[-1]

    calls = tapo_camera.calls
    for _ in range(5):  # oynatıcı yeniden bağlanmaya çalışsa da kameraya gidilmez
        assert service.ensure_valid(camera.id)
    assert tapo_camera.calls == calls


def test_recheck_after_drop_is_rate_limited(service, tapo_camera):
    camera = service.create("Bahçe", "tapo", TAPO)
    calls = tapo_camera.calls
    service.mark_stale(camera.id)
    service.ensure_valid(camera.id)  # az önce doğrulandı: hemen tekrar sorulmaz
    assert tapo_camera.calls == calls


def test_go2rtc_auth_error_stops_stream_for_any_brand(service, streams):
    camera = service.create("Kapı", "rtsp", {"url": "rtsp://kullanici:sifre@10.0.0.5:554/stream1"})
    assert streams.applied[-1]
    live_proxy._on_stream_error(service, camera.id, "streams: rtsp: 401 Unauthorized")
    assert streams.applied[-1] == {}
    assert service.public_view(camera)["problem"]
    assert service.ensure_valid(camera.id)  # kullanıcı düzeltene kadar yeniden bağlanılmaz


@pytest.mark.parametrize("error", ["mse: streams: wrong user/pass", "streams: 401 Unauthorized"])
def test_go2rtc_auth_messages_are_recognised(error):
    assert live_proxy.AUTH_ERROR.search(error)


def test_other_stream_errors_only_trigger_a_recheck(service, streams):
    camera = service.create("Kapı", "rtsp", {"url": "rtsp://10.0.0.5:554/stream1"})
    live_proxy._on_stream_error(service, camera.id, "streams: dial tcp 10.0.0.5:554: i/o timeout")
    assert streams.applied[-1] and service.public_view(camera)["problem"] is None
    assert camera.id in service._stale


def test_error_messages_are_recognised():
    assert live_proxy._error_of(json.dumps({"type": "error", "value": "401"})) == "401"
    assert live_proxy._error_of(json.dumps({"type": "webrtc/answer", "value": "x"})) is None
    assert live_proxy._error_of("not json with \"error\"") is None


def test_stopped_camera_is_refused_with_reason(repository, streams, view_repository, tapo_camera):
    app = create_app(repository=repository, streams=streams, views=view_repository)
    with TestClient(app) as client:
        service = app.state.service
        camera = service.create("Bahçe", "tapo", TAPO)
        src = service.public_view(camera)["streams"]["hd"]
        _age(service, camera.id, 120)
        tapo_camera.reject = True
        with client.websocket_connect(f"/api/live/ws?src={src}") as ws:
            message = json.loads(ws.receive_text())
            assert message["type"] == "panel-stopped" and "tanımıyor" in message["value"]
            with pytest.raises(WebSocketDisconnect):
                ws.receive_text()
        assert not app.state.viewers


def test_watcher_checks_only_watched_cameras(service):
    a = service.create("Bahçe", "tapo", TAPO)
    b = service.create("Kapı", "tapo", {**TAPO, "host": "192.168.1.104"})
    checked = []
    service.ensure_valid = lambda camera_id, max_age: checked.append(camera_id)

    async def scenario():
        task = asyncio.create_task(_watch(service, Counter({a.id: 1}), 0.01))
        await asyncio.sleep(0.05)
        task.cancel()

    asyncio.run(scenario())
    assert checked and set(checked) == {a.id}
    assert b.id not in checked
