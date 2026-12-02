import pytest

from app.domain import NotFoundError, UnsupportedError, ValidationError
from app.repository import JsonCameraRepository
from app.service import SECRET_MASK

TAPO = {"host": "192.168.1.103", "cloud_password": "gizli"}
DVR = {"template": "xmeye", "host": "192.168.1.105", "username": "admin", "channel": 1}


def test_create_assigns_slug_ids_and_syncs_streams(service, streams):
    first = service.create("Bahçe Kamerası", "tapo", TAPO)
    second = service.create("Bahçe Kamerası", "rtsp", DVR)
    assert (first.id, second.id) == ("bahce-kamerasi", "bahce-kamerasi-2")
    assert set(streams.applied[-1]) == {"bahce-kamerasi", "bahce-kamerasi-2", "bahce-kamerasi-2_sd"}


def test_public_view_masks_secrets_and_lists_features(service):
    view = service.public_view(service.create("Bahce", "tapo", TAPO))
    assert view["settings"]["cloud_password"] == SECRET_MASK
    assert view["settings"]["rtsp_password"] == ""  # boş şifre maskelenmez
    assert view["streams"] == {"hd": "bahce"}
    assert view["features"] == {"controls": True, "recordings": True, "talk": True}
    assert service.public_view(service.create("DVR", "rtsp", DVR))["features"] == \
        {"controls": False, "recordings": False, "talk": False}


@pytest.mark.parametrize("sent", ["", SECRET_MASK, None])
def test_update_keeps_secret_when_not_changed(service, sent):
    camera = service.create("Bahce", "tapo", TAPO)
    updated = service.update(camera.id, "Bahçe", "tapo", {"host": "192.168.1.150", "cloud_password": sent})
    assert updated.settings["cloud_password"] == "gizli"
    assert updated.settings["host"] == "192.168.1.150"
    assert updated.id == camera.id


def test_update_changes_secret_when_given(service):
    camera = service.create("Bahce", "tapo", TAPO)
    assert service.update(camera.id, "Bahce", "tapo", {**TAPO, "cloud_password": "yeni"}).settings["cloud_password"] == "yeni"


def test_changing_kind_does_not_carry_old_secrets(service):
    camera = service.create("Kamera", "tapo", TAPO)
    with pytest.raises(ValidationError):
        service.update(camera.id, "Kamera", "rtsp", {"template": "custom", "url": ""})


def test_check_draft_uses_saved_secret_when_field_left_blank(service, monkeypatch):
    camera = service.create("Bahce", "tapo", TAPO)
    seen = {}
    monkeypatch.setattr("app.adapters.tapo.TapoAdapter.check",
                        lambda self, settings: seen.update(settings) or "sonuç")
    assert service.check_draft("tapo", {"host": "h2", "cloud_password": ""}, camera.id) == "sonuç"
    assert seen == {"host": "h2", "cloud_password": "gizli", "rtsp_username": "", "rtsp_password": ""}


def test_capabilities_missing_raise_unsupported(service):
    camera = service.create("DVR", "rtsp", DVR)
    with pytest.raises(UnsupportedError):
        service.controls(camera.id)
    with pytest.raises(UnsupportedError):
        service.recordings(camera.id)


def test_delete_and_missing(service, streams):
    camera = service.create("Bahce", "tapo", TAPO)
    service.delete(camera.id)
    assert streams.applied[-1] == {}
    with pytest.raises(NotFoundError):
        service.delete(camera.id)


def test_blank_name_rejected(service):
    with pytest.raises(ValidationError):
        service.create("  ", "tapo", TAPO)


def test_repository_persists_to_disk(service, tmp_path):
    service.create("Bahce", "tapo", TAPO)
    assert [c.name for c in JsonCameraRepository(tmp_path / "cameras.json").list()] == ["Bahce"]
