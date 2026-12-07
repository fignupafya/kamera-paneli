"""Tapo kameranın hatalı girişlerde kilitlenmemesi için alınan önlemler."""

import pytest

from app.domain import AuthenticationError, ValidationError
from app.integrations.tapo import TapoSession

TAPO = {"host": "192.168.1.103", "cloud_password": "dogru"}


def test_wrong_password_is_never_saved_or_streamed(service, streams, repository, tapo_camera):
    tapo_camera.reject = True
    with pytest.raises(ValidationError, match="tanımıyor"):
        service.create("Bahçe", "tapo", TAPO)
    assert repository.list() == []
    assert all("tapo://" not in src for applied in streams.applied for src in applied.values())


def test_wrong_password_rejected_on_update_keeps_old_one(service, repository, tapo_camera):
    camera = service.create("Bahçe", "tapo", TAPO)
    tapo_camera.reject = True
    with pytest.raises(ValidationError):
        service.update(camera.id, "Bahçe", "tapo", {**TAPO, "cloud_password": "yanlis"})
    assert repository.get(camera.id).settings["cloud_password"] == "dogru"


def test_password_that_becomes_invalid_stops_stream_and_is_not_retried(service, streams, tapo_camera):
    camera = service.create("Bahçe", "tapo", TAPO)
    assert camera.id in streams.applied[-1]

    tapo_camera.reject = True  # ör. TP-Link şifresi sonradan değişti
    service._verified_at[camera.id] -= 120
    service.ensure_valid(camera.id)  # izlenirken yapılan denetim
    assert camera.id not in streams.applied[-1]
    view = service.public_view(camera)
    assert view["problem"] and view["streams"] == {}
    assert view["features"] == {"controls": False, "recordings": False, "talk": False}

    calls = tapo_camera.calls
    for _ in range(5):
        service.ensure_valid(camera.id, max_age=0)
        service.sync_streams()
    assert tapo_camera.calls == calls  # durdurulan kamera kullanıcı düzeltene kadar hiç denenmez

    tapo_camera.reject = False
    service.update(camera.id, "Bahçe", "tapo", {**TAPO, "cloud_password": "yeni-dogru"})
    assert camera.id in streams.applied[-1] and service.public_view(camera)["problem"] is None


def test_unreachable_camera_can_still_be_saved(service, monkeypatch):
    from app.domain import DeviceError

    def offline(session):
        raise DeviceError("Kameraya ulaşılamadı")

    monkeypatch.setattr("app.adapters.tapo.device_info", offline)
    assert service.create("Bahçe", "tapo", TAPO).settings["host"] == "192.168.1.103"


def test_go2rtc_is_not_restarted_when_nothing_changed(service, streams):
    service.create("Bahçe", "tapo", TAPO)
    count = len(streams.applied)
    service.sync_streams()
    service.sync_streams()
    assert len(streams.applied) == count


def test_camera_lockout_blocks_every_password_until_it_ends():
    from app.integrations.tapo import device_error, _locked_until

    attempts = []

    def locked_camera():
        attempts.append(1)
        raise device_error(Exception("Temporary Suspension: Try again in 1800 seconds"))

    first, other = TapoSession("10.0.0.9", "sifre-1"), TapoSession("10.0.0.9", "sifre-2")
    first.new_client = other.new_client = locked_camera
    with pytest.raises(AuthenticationError, match=r"30 dakika sonra \(saat \d\d:\d\d\)") as error:
        first.call(lambda t: t.getBasicInfo())
    assert error.value.retry_after == 1800
    with pytest.raises(AuthenticationError, match="kilitledi"):
        other.call(lambda t: t.getBasicInfo())  # başka şifre de denenmez
    assert len(attempts) == 1
    _locked_until.clear()


def test_session_does_not_retry_login_during_cooldown():
    session = TapoSession("h", "yanlis")
    attempts = []

    def login():
        attempts.append(1)
        raise AuthenticationError("Kamera bu TP-Link şifresini tanımıyor.")

    session.new_client = login
    for _ in range(5):
        with pytest.raises(AuthenticationError):
            session.call(lambda t: t.getBasicInfo())
    assert len(attempts) == 1  # yalnızca ilk deneme kameraya gider
