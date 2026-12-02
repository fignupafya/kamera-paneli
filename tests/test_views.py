import pytest

from app.domain import NotFoundError, ValidationError
from app.views import ALL_VIEW_ID

DVR = {"template": "xmeye", "host": "192.168.1.105"}


@pytest.fixture
def cams(service):
    """Ada göre: Bahçe, Kamera 1, Kamera 2."""
    return [service.create(name, "rtsp", {**DVR, "channel": n}).id
            for n, name in enumerate(["Kamera 2", "Bahçe", "Kamera 1"], start=1)]


def test_all_view_lists_every_camera_by_name_until_reordered(views, cams):
    (all_view,) = views.list()
    assert (all_view.id, all_view.name) == (ALL_VIEW_ID, "Tümü")
    assert all_view.camera_ids == ["bahce", "kamera-1", "kamera-2"]

    views.update(ALL_VIEW_ID, "yok sayılır", ["kamera-2", "bahce"], columns=2)
    all_view = views.get(ALL_VIEW_ID)
    assert all_view.camera_ids == ["kamera-2", "bahce", "kamera-1"]  # sırada olmayan sona eklenir
    assert (all_view.name, all_view.columns) == ("Tümü", 2)


def test_new_camera_appears_at_end_of_all_view(views, service, cams):
    views.update(ALL_VIEW_ID, "", ["kamera-2", "kamera-1", "bahce"])
    service.create("Arka kapı", "rtsp", {**DVR, "channel": 4})
    assert views.get(ALL_VIEW_ID).camera_ids == ["kamera-2", "kamera-1", "bahce", "arka-kapi"]


def test_custom_view_keeps_given_order_and_drops_unknown_and_duplicates(views, cams):
    view = views.create("Ön cephe", ["kamera-2", "yok", "bahce", "kamera-2"], columns=1)
    assert view.id == "on-cephe"
    assert view.camera_ids == ["kamera-2", "bahce"]
    assert [v.name for v in views.list()] == ["Tümü", "Ön cephe"]


def test_deleted_camera_disappears_from_views(views, service, cams):
    views.create("Ön", ["kamera-1", "bahce"])
    service.delete("bahce")
    assert views.get("on").camera_ids == ["kamera-1"]
    assert "bahce" not in views.get(ALL_VIEW_ID).camera_ids


def test_rename_and_delete_custom_view(views, cams):
    view = views.create("Ön", ["kamera-1"])
    views.update(view.id, "Ön cephe", ["bahce", "kamera-1"], 3)
    renamed = views.get(view.id)
    assert (renamed.id, renamed.name, renamed.camera_ids, renamed.columns) == ("on", "Ön cephe", ["bahce", "kamera-1"], 3)
    views.delete(view.id)
    with pytest.raises(NotFoundError):
        views.get(view.id)


def test_view_rules(views, cams):
    with pytest.raises(ValidationError, match="silinemez"):
        views.delete(ALL_VIEW_ID)
    with pytest.raises(ValidationError, match="boş"):
        views.create("  ", [])
    with pytest.raises(ValidationError, match="Sütun"):
        views.create("Geniş", [], columns=9)
    with pytest.raises(NotFoundError):
        views.update("yok", "x", [])
    assert views.create("Tümü", []).id != ALL_VIEW_ID  # özel id ile çakışmaz


def test_views_api(client):
    for n in (1, 2):
        client.post("/api/cameras", json={"name": f"Kamera {n}", "kind": "rtsp", "settings": {**DVR, "channel": n}})
    created = client.post("/api/views", json={"name": "İkili", "camera_ids": ["kamera-2", "kamera-1"], "columns": 2})
    assert created.status_code == 201
    listed = client.get("/api/views").json()
    assert [v["id"] for v in listed] == ["all", "ikili"]
    assert listed[1] == {"id": "ikili", "name": "İkili", "camera_ids": ["kamera-2", "kamera-1"], "columns": 2}
    assert client.put("/api/views/all", json={"camera_ids": ["kamera-2"]}).json()["camera_ids"] == ["kamera-2", "kamera-1"]
    assert client.delete("/api/views/all").status_code == 422
    assert client.delete("/api/views/ikili").status_code == 204
    assert client.put("/api/views/ikili", json={"name": "x"}).status_code == 404
