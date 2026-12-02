"""ONVIF: gerçek kamera yerine, kameraların SOAP cevaplarını taklit eden sahte HTTP katmanı."""

import io
import urllib.error

import pytest

from app.adapters import get_adapter
from app.domain import StreamQuality, ValidationError

ENV = ('<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" xmlns:tt="http://www.onvif.org/ver10/schema" '
       'xmlns:trt="http://www.onvif.org/ver10/media/wsdl" xmlns:tptz="http://www.onvif.org/ver20/ptz/wsdl" '
       'xmlns:tds="http://www.onvif.org/ver10/device/wsdl"><s:Body>{}</s:Body></s:Envelope>')

RESPONSES = {
    "GetSystemDateAndTime": "<tds:GetSystemDateAndTimeResponse><tds:SystemDateAndTime><tt:UTCDateTime>"
        "<tt:Time><tt:Hour>10</tt:Hour><tt:Minute>0</tt:Minute><tt:Second>0</tt:Second></tt:Time>"
        "<tt:Date><tt:Year>2026</tt:Year><tt:Month>12</tt:Month><tt:Day>2</tt:Day></tt:Date>"
        "</tt:UTCDateTime></tds:SystemDateAndTime></tds:GetSystemDateAndTimeResponse>",
    "GetCapabilities": "<tds:GetCapabilitiesResponse><tds:Capabilities>"
        "<tt:Media><tt:XAddr>http://10.0.0.99:8000/onvif/Media</tt:XAddr></tt:Media>"
        "<tt:PTZ><tt:XAddr>http://10.0.0.99:8000/onvif/PTZ</tt:XAddr></tt:PTZ>"
        "<tt:Imaging><tt:XAddr>http://10.0.0.99:8000/onvif/Imaging</tt:XAddr></tt:Imaging>"
        "</tds:Capabilities></tds:GetCapabilitiesResponse>",
    "GetProfiles": "<trt:GetProfilesResponse>"
        '<trt:Profiles token="sub"><tt:VideoSourceConfiguration><tt:SourceToken>vs1</tt:SourceToken></tt:VideoSourceConfiguration>'
        "<tt:VideoEncoderConfiguration><tt:Resolution><tt:Width>640</tt:Width><tt:Height>360</tt:Height></tt:Resolution>"
        "</tt:VideoEncoderConfiguration><tt:PTZConfiguration/></trt:Profiles>"
        '<trt:Profiles token="main"><tt:VideoSourceConfiguration><tt:SourceToken>vs1</tt:SourceToken></tt:VideoSourceConfiguration>'
        "<tt:VideoEncoderConfiguration><tt:Resolution><tt:Width>2560</tt:Width><tt:Height>1440</tt:Height></tt:Resolution>"
        "</tt:VideoEncoderConfiguration><tt:PTZConfiguration/></trt:Profiles></trt:GetProfilesResponse>",
    "GetPresets": '<tptz:GetPresetsResponse><tptz:Preset token="1"><tt:Name>Kapı</tt:Name></tptz:Preset></tptz:GetPresetsResponse>',
    "GetImagingSettings": "<GetImagingSettingsResponse><ImagingSettings><tt:IrCutFilter>AUTO</tt:IrCutFilter></ImagingSettings></GetImagingSettingsResponse>",
    "GetDeviceInformation": "<tds:GetDeviceInformationResponse><tds:Manufacturer>Örnek</tds:Manufacturer>"
        "<tds:Model>PTZ-1</tds:Model><tds:FirmwareVersion>1.0</tds:FirmwareVersion></tds:GetDeviceInformationResponse>",
}

FAULT = ('<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" xmlns:ter="http://www.onvif.org/ver10/error">'
         "<s:Body><s:Fault><s:Code><s:Value>s:Sender</s:Value><s:Subcode><s:Value>ter:NotAuthorized</s:Value>"
         '</s:Subcode></s:Code><s:Reason><s:Text xml:lang="en">Sender not authorized</s:Text></s:Reason></s:Fault>'
         "</s:Body></s:Envelope>")


class FakeCamera:
    def __init__(self, password="dogru"):
        self.password = password
        self.requests = []  # (url, eylem, gövde)

    def urlopen(self, request, timeout=None):
        body = request.data.decode()
        action = next((name for name in [*RESPONSES, "ContinuousMove", "Stop", "GotoPreset", "SetImagingSettings",
                                         "GetStreamUri", "SystemReboot"] if f":{name}" in body), "?")
        self.requests.append((request.full_url, action, body))
        authorized = action == "GetSystemDateAndTime" or "PasswordDigest" in body
        if not authorized or self.password != "dogru":
            raise urllib.error.HTTPError(request.full_url, 400, "Bad Request", {}, io.BytesIO(FAULT.encode()))
        if action == "GetStreamUri":
            token = "main" if "<trt:ProfileToken>main<" in body else "sub"
            payload = f"<trt:GetStreamUriResponse><trt:MediaUri><tt:Uri>rtsp://admin:x@10.0.0.99:554/{token}</tt:Uri></trt:MediaUri></trt:GetStreamUriResponse>"
        else:
            payload = RESPONSES.get(action, "<ok/>")
        return io.BytesIO(ENV.format(payload).encode())


@pytest.fixture
def camera(monkeypatch):
    fake = FakeCamera()
    monkeypatch.setattr("urllib.request.urlopen", fake.urlopen)
    monkeypatch.setattr("time.sleep", lambda s: None)
    return fake


SETTINGS = {"host": "192.168.1.50", "port": 8000, "username": "admin", "password": "p@ss"}


def discovered():
    adapter = get_adapter("onvif")
    return adapter, adapter.discover(adapter.validate(SETTINGS))


def test_discovery_picks_highest_resolution_and_adds_credentials(camera):
    adapter, settings = discovered()
    assert (settings["profile"], settings["video_source"], settings["ptz"]) == ("main", "vs1", True)
    assert settings["stream_main"] == "rtsp://10.0.0.99:554/main"  # kameranın verdiği kullanıcı bilgisi atılır
    assert adapter.stream_sources(settings) == {
        StreamQuality.HD: "rtsp://admin:p%40ss@10.0.0.99:554/main",
        StreamQuality.SD: "rtsp://admin:p%40ss@10.0.0.99:554/sub",
    }
    # Kameranın bildirdiği iç adres yerine kullanıcının girdiği IP/port kullanılır
    assert all(url.startswith("http://192.168.1.50:8000/") for url, _, _ in camera.requests)


def test_wrong_password_is_not_saved(camera, service):
    camera.password = "baska"
    with pytest.raises(ValidationError, match="şifre yanlış"):
        service.create("Ön kapı", "onvif", SETTINGS)


def test_controls_ptz_presets_day_night(camera):
    adapter, settings = discovered()
    controls = adapter.controls(settings)
    state = controls.state()
    assert state.ptz and [(p.id, p.name) for p in state.presets] == [("1", "Kapı")]
    day_night = next(c for c in state.controls if c.key == "day_night")
    assert (day_night.type, day_night.value) == ("choice", "AUTO")

    camera.requests.clear()
    controls.move(15, 0)
    actions = [action for _, action, _ in camera.requests]
    assert actions[-2:] == ["ContinuousMove", "Stop"]
    assert 'x="0.50" y="0.00"' in camera.requests[-2][2]

    controls.set("day_night", "OFF")
    assert "<tt:IrCutFilter>OFF</tt:IrCutFilter>" in camera.requests[-1][2]


def test_check_reports_device_and_supported_services(camera):
    result = get_adapter("onvif").check(SETTINGS)
    assert result.ok and "döndürme" in result.message and result.details["model"] == "PTZ-1"


def test_editing_keeps_discovered_values_through_validation():
    adapter = get_adapter("onvif")
    clean = adapter.validate({**SETTINGS, "stream_main": "rtsp://h/main", "profile": "main", "evil": 1})
    assert clean["stream_main"] == "rtsp://h/main" and "evil" not in clean
