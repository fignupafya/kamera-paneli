import pytest

from app.adapters import get_adapter
from app.adapters.base import rtsp_url
from app.domain import StreamQuality, ValidationError

HD, SD = StreamQuality.HD, StreamQuality.SD


# ---------------------------------------------------------------- RTSP şablonları

def rtsp(**settings):
    adapter = get_adapter("rtsp")
    return adapter.stream_sources(adapter.validate(settings))


def test_xmeye_template_matches_device_format():
    sources = rtsp(template="xmeye", host="192.168.1.105", username="admin", channel="2")
    assert sources[HD] == "rtsp://192.168.1.105:554/user=admin&password=&channel=2&stream=0.sdp?real_stream"
    assert sources[SD].endswith("channel=2&stream=1.sdp?real_stream")


def test_tapo_rtsp_template_encodes_credentials():
    sources = rtsp(template="tapo", host="192.168.1.103", username="bahce", password="p@ss:w/rd")
    assert sources[HD] == "rtsp://bahce:p%40ss%3Aw%2Frd@192.168.1.103:554/stream1"
    assert sources[SD] == "rtsp://bahce:p%40ss%3Aw%2Frd@192.168.1.103:554/stream2"


def test_hikvision_template_uses_channel():
    assert rtsp(template="hikvision", host="h", username="u", password="p", channel=3)[HD] == \
        "rtsp://u:p@h:554/Streaming/Channels/301"


def test_custom_url_without_sd_has_only_hd():
    adapter = get_adapter("rtsp")
    settings = adapter.validate({"url": "rtsp://10.0.0.5:8554/live"})  # şablon seçilmezse özel adres
    assert adapter.stream_sources(settings) == {HD: "rtsp://10.0.0.5:8554/live"}
    assert adapter.endpoint(settings) == ("10.0.0.5", 8554)


def test_validation_only_requires_fields_of_chosen_template():
    adapter = get_adapter("rtsp")
    with pytest.raises(ValidationError, match="RTSP adresi"):
        adapter.validate({"template": "custom"})
    with pytest.raises(ValidationError, match="IP adresi"):
        adapter.validate({"template": "xmeye"})
    clean = adapter.validate({"template": "xmeye", "host": "h", "url": "rtsp://gereksiz"})
    assert "url" not in clean  # seçili şablona ait olmayan alan saklanmaz


def test_invalid_select_and_number():
    adapter = get_adapter("rtsp")
    with pytest.raises(ValidationError, match="geçersiz seçim"):
        adapter.validate({"template": "yok", "url": "rtsp://h/x"})
    with pytest.raises(ValidationError, match="sayı"):
        adapter.validate({"template": "xmeye", "host": "h", "port": "abc"})


# ---------------------------------------------------------------- Tapo

def tapo(**settings):
    adapter = get_adapter("tapo")
    return adapter, adapter.validate(settings)


def test_tapo_with_cloud_password_streams_over_tapo_protocol_and_has_capabilities():
    adapter, settings = tapo(host="192.168.1.103", cloud_password="g!zli şifre")
    assert adapter.stream_sources(settings) == {HD: "tapo://g%21zli%20%C5%9Fifre@192.168.1.103"}
    assert adapter.controls(settings) is not None
    assert adapter.recordings(settings) is not None


def test_tapo_prefers_camera_account_for_live_view():
    adapter, settings = tapo(host="h", cloud_password="x", rtsp_username="u", rtsp_password="p")
    assert adapter.stream_sources(settings) == {HD: "rtsp://u:p@h:554/stream1", SD: "rtsp://u:p@h:554/stream2"}


def test_tapo_with_only_camera_account_has_no_controls():
    adapter, settings = tapo(host="h", rtsp_username="u", rtsp_password="p")
    assert adapter.controls(settings) is None and adapter.recordings(settings) is None


def test_tapo_requires_some_password():
    with pytest.raises(ValidationError, match="TP-Link"):
        tapo(host="h")


def test_unknown_kind_and_removed_xmeye_kind():
    for kind in ("yok", "xmeye"):
        with pytest.raises(ValidationError):
            get_adapter(kind)


def test_rtsp_url_without_credentials():
    assert rtsp_url("h", 554, "/a") == "rtsp://h:554/a"
