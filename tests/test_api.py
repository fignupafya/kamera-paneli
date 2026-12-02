from app.service import SECRET_MASK

TAPO = {"host": "192.168.1.103", "cloud_password": "gizli"}


def test_kinds_lists_all_camera_types_with_templates(client):
    kinds = {k["kind"]: k for k in client.get("/api/kinds").json()}
    assert set(kinds) == {"tapo", "onvif", "rtsp"}
    template = next(f for f in kinds["rtsp"]["fields"] if f["key"] == "template")
    assert {"custom", "xmeye", "tapo", "hikvision", "dahua"} <= {o["value"] for o in template["options"]}
    url = next(f for f in kinds["rtsp"]["fields"] if f["key"] == "url")
    assert url["visible_when"] == {"template": ["custom"]}


def test_crud_flow_never_returns_password(client):
    created = client.post("/api/cameras", json={"name": "Bahçe", "kind": "tapo", "settings": TAPO})
    assert created.status_code == 201
    camera = created.json()
    assert camera["settings"]["cloud_password"] == SECRET_MASK
    assert "gizli" not in client.get("/api/cameras").text

    updated = client.put(f"/api/cameras/{camera['id']}",
                         json={"name": "Bahçe 2", "kind": "tapo", "settings": {**TAPO, "cloud_password": SECRET_MASK}})
    assert updated.json()["name"] == "Bahçe 2"

    assert client.delete(f"/api/cameras/{camera['id']}").status_code == 204
    assert client.get("/api/cameras").json() == []


def test_errors_map_to_http_codes(client):
    assert client.post("/api/cameras", json={"name": "x", "kind": "tapo", "settings": {}}).status_code == 422
    assert client.post("/api/cameras", json={"name": "x", "kind": "yok", "settings": {}}).status_code == 422
    assert client.delete("/api/cameras/yok").status_code == 404
    assert client.post("/api/cameras/yok/check").status_code == 404


def test_capability_endpoints_report_unsupported_for_rtsp(client):
    camera = client.post("/api/cameras", json={"name": "DVR", "kind": "rtsp",
                                               "settings": {"template": "xmeye", "host": "127.0.0.1"}}).json()
    response = client.get(f"/api/cameras/{camera['id']}/controls")
    assert response.status_code == 400 and "ayar paneli" in response.json()["detail"]
    assert client.get(f"/api/cameras/{camera['id']}/recordings/days").status_code == 400


def test_draft_check_reports_unreachable_without_saving(client):
    result = client.post("/api/check", json={"kind": "rtsp", "settings": {"url": "rtsp://127.0.0.1:9/x"}}).json()
    assert result["ok"] is False
    assert client.get("/api/cameras").json() == []


def test_invalid_recording_range_and_move_limits(client):
    camera = client.post("/api/cameras", json={"name": "B", "kind": "tapo", "settings": TAPO}).json()
    assert client.get(f"/api/cameras/{camera['id']}/recordings/20-10.mp4").status_code == 422
    assert client.post(f"/api/cameras/{camera['id']}/move", json={"dx": 500, "dy": 0}).status_code == 422


def test_status_and_static_page(client):
    assert client.get("/api/status").json()["go2rtc_running"] is True
    page = client.get("/")
    assert page.status_code == 200 and "<title>Kameralar</title>" in page.text
    for module in ("main", "home", "camera", "controls", "recordings", "live", "editor", "state", "ui", "icons", "api"):
        assert client.get(f"/js/{module}.js").status_code == 200, module
