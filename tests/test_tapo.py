"""Tapo entegrasyonu: gerçek kamera yerine pytapo'nun Tapo sınıfını taklit eden sahte nesne."""

import asyncio
import os
from datetime import date

import pytest

from app.domain import AuthenticationError, DeviceError, Recording, UnsupportedError
from app.integrations.tapo import TapoControls, TapoRecordings, TapoSession, device_error, explain, find_values
from app.recording_cache import RecordingCache


class FakeTapo:
    """pytapo.Tapo'nun kullandığımız kısmı; cevap biçimleri pytapo kaynak kodundan."""

    def __init__(self):
        self.calls = []
        self.privacy = "off"

    def getPrivacyMode(self):
        return {"enabled": self.privacy}

    def setPrivacyMode(self, enabled):
        self.privacy = "on" if enabled else "off"

    def getForceWhitelampState(self):
        return False

    def getNightVisionModeConfig(self):
        return {"image": {"switch": {"night_vision_mode": "md_night_vision"}}}

    def setNightVisionModeConfig(self, mode):
        self.calls.append(("night", mode))

    def getDayNightModeConfig(self):
        raise Exception("Error: -40106")  # bu model desteklemiyor

    def getMotionDetection(self):
        return {"enabled": "on", "digital_sensitivity": "50"}

    def getPersonDetection(self):
        return {"enabled": "off"}

    def getAutoTrackTarget(self):
        return {"enabled": "off"}

    def getAlarm(self):
        return {"enabled": "on", "alarm_mode": ["sound"]}

    def getLED(self):
        return {"enabled": "on"}

    def getPresets(self):
        return {"1": "Kapı", "2": "Bahçe"}

    def moveMotor(self, x, y):
        self.calls.append(("move", x, y))

    def setPreset(self, preset_id):
        self.calls.append(("preset", preset_id))

    def startManualAlarm(self):
        self.calls.append(("siren",))

    def getTimeCorrection(self):
        return 10800

    def getRecordingsList(self):
        return [{"search_results_1": {"date": "20261201"}}, {"search_results_2": {"date": "20261202"}}]

    def getRecordings(self, day):
        assert day == "20261202"
        return [{"search_video_results_1": {"startTime": 1000, "endTime": 1060, "vedio_type": 2}},
                {"search_video_results_2": {"startTime": 500, "endTime": 530, "vedio_type": 2}}]


@pytest.fixture
def fake():
    return FakeTapo()


@pytest.fixture
def session(fake):
    s = TapoSession("192.168.1.103", "sifre")
    s.new_client = lambda: fake
    return s


def test_state_lists_only_supported_settings_with_values(session):
    state = TapoControls(session).state()
    values = {c.key: c.value for c in state.controls if c.type != "action"}
    assert values == {"privacy": False, "spotlight": False, "night_vision": "md_night_vision", "motion": True,
                      "person": False, "auto_track": False, "alarm": True, "led": True}
    assert "day_night" not in values  # desteklenmeyen ayar gizlenir
    assert state.ptz and [p.name for p in state.presets] == ["Kapı", "Bahçe"]
    assert {"siren_start", "reboot", "calibrate"} <= {c.key for c in state.controls if c.type == "action"}
    assert {c.key: c.group for c in state.controls}["spotlight"] == "Işık"


class LampAndAudioTapo(FakeTapo):
    """C520WS gibi: ışık 'beyaz lamba durumu' ile, ses ayarları audio_config ile."""

    def __init__(self):
        super().__init__()
        self.lamp = 0
        self.audio = {"speaker": {"volume": "100"}, "microphone": {"volume": "80", "mute": "off"},
                      "record_audio": {"enabled": "on"}}

    def getWhitelampStatus(self):
        return {"status": self.lamp, "rest_time": 0}

    def reverseWhitelampStatus(self):
        self.lamp = 0 if self.lamp else 1

    def getForceWhitelampState(self):
        raise Exception("Switch force_wtl_state is not supported by this camera")

    def getAudioConfig(self):
        return {"audio_config": self.audio}

    def setSpeakerVolume(self, volume):
        self.audio["speaker"]["volume"] = str(volume)

    def setMicrophone(self, volume=None, mute=None):
        if mute is not None:
            self.audio["microphone"]["mute"] = "on" if mute else "off"

    def startManualAlarm(self):
        raise Exception('Error: UNSUPPORTED_METHOD, Response: {"error_code": -40106}')


@pytest.fixture
def lamp_session():
    s = TapoSession("192.168.1.104", "sifre")
    fake = LampAndAudioTapo()
    s.new_client = lambda: fake
    return s, fake


def test_setting_uses_the_way_the_camera_supports(lamp_session):
    session, fake = lamp_session
    controls = TapoControls(session)
    state = {c.key: c for c in controls.state().controls}
    assert state["spotlight"].value is False and session.chosen_way["spotlight"] == 0
    controls.set("spotlight", True)
    controls.set("spotlight", True)  # zaten açık: tekrar çevirmez
    assert fake.lamp == 1
    controls.set("spotlight", False)
    assert fake.lamp == 0


def test_state_reads_each_camera_query_once(lamp_session):
    session, fake = lamp_session
    calls = []
    original = fake.getAudioConfig
    fake.getAudioConfig = lambda: calls.append(1) or original()
    TapoControls(session).state()
    assert len(calls) == 1  # 4 ses ayarı tek sorgu


def test_audio_settings_and_ranges(lamp_session):
    session, fake = lamp_session
    controls = TapoControls(session)
    state = {c.key: c for c in controls.state().controls}
    assert state["microphone"].value is True
    assert (state["speaker_volume"].type, state["speaker_volume"].value, state["speaker_volume"].max) == ("range", 100, 100)
    controls.set("speaker_volume", 40)
    controls.set("microphone", False)
    assert fake.audio["speaker"]["volume"] == "40" and fake.audio["microphone"]["mute"] == "on"
    with pytest.raises(UnsupportedError):
        controls.set("speaker_volume", 300)


def test_unsupported_action_is_hidden_after_first_try(lamp_session):
    session, _ = lamp_session
    controls = TapoControls(session)
    assert "siren_start" in {c.key for c in controls.state().controls}
    with pytest.raises(UnsupportedError, match="desteklemiyor"):
        controls.run("siren_start")
    assert "siren_start" not in {c.key for c in controls.state().controls}


def test_set_toggle_choice_move_preset_and_action(session, fake):
    controls = TapoControls(session)
    controls.set("privacy", True)
    controls.set("night_vision", "wtl_night_vision")
    controls.move(15, 0)
    controls.goto_preset("2")
    controls.run("siren_start")
    assert fake.privacy == "on"
    assert fake.calls == [("night", "wtl_night_vision"), ("move", 15, 0), ("preset", "2"), ("siren",)]


def test_invalid_setting_and_choice_rejected(session):
    controls = TapoControls(session)
    with pytest.raises(UnsupportedError):
        controls.set("yok", True)
    with pytest.raises(UnsupportedError):
        controls.set("night_vision", "disko")
    with pytest.raises(UnsupportedError):
        controls.run("yok")


def test_recordings_are_converted_to_real_time_and_sorted(session):
    source = TapoRecordings(session)
    assert source.days() == [date(2026, 12, 2), date(2026, 12, 1)]
    assert source.recordings(date(2026, 12, 2)) == [Recording(11300, 11330), Recording(11800, 11860)]


def test_wrong_password_and_lockout_messages():
    assert "şifresini tanımıyor" in explain(Exception("Invalid authentication data"))
    assert "kilitledi" in explain(Exception("Temporary Suspension: Try again in 1800 seconds"))
    assert "ulaşılamadı" in explain(ConnectionError("Connection refused"), "1.2.3.4")


def test_login_failure_is_an_authentication_error_and_stops_reading():
    s = TapoSession("h", "yanlis")

    def failing_client():
        raise device_error(Exception("Invalid authentication data"))

    s.new_client = failing_client
    with pytest.raises(AuthenticationError, match="şifresini tanımıyor"):
        TapoControls(s).state()
    assert isinstance(device_error(ConnectionError("Connection refused")), DeviceError)
    assert not isinstance(device_error(ConnectionError("Connection refused")), AuthenticationError)


def test_find_values_walks_nested_structures():
    assert list(find_values({"a": [{"date": 1}, {"b": {"date": 2}}]}, "date")) == [1, 2]


class FakeSource:
    def __init__(self):
        self.fetched = []

    async def fetch(self, recording, destination):
        self.fetched.append(recording)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"ham")


def fake_cache(tmp_path, keep=40):
    return RecordingCache(
        tmp_path, keep=keep,
        web_ready=lambda src, dst: dst.write_bytes(src.read_bytes() + b"+temiz"),
        compatible=lambda src, dst: dst.write_bytes(src.read_bytes() + b"+720p"),
    )


def test_recording_cache_downloads_once_and_cleans_up(tmp_path):
    source, cache, rec = FakeSource(), fake_cache(tmp_path, keep=1), Recording(1, 2)
    first = asyncio.run(cache.get("bahce", rec, source))
    second = asyncio.run(cache.get("bahce", rec, source))
    assert first == second and first.read_bytes() == b"ham+temiz" and len(source.fetched) == 1
    assert not list(tmp_path.glob("*/*.raw.mp4"))  # ham indirme silinir
    os.utime(first, (first.stat().st_atime, first.stat().st_mtime - 60))  # aynı anda yazılan dosyalar eşit sayılmasın
    asyncio.run(cache.get("bahce", Recording(3, 4), source))
    assert not first.exists()  # en fazla `keep` dosya tutulur


def test_recording_cache_limits_total_size(tmp_path):
    source = FakeSource()
    cache = RecordingCache(tmp_path, keep=40, max_bytes=2500,
                           web_ready=lambda src, dst: dst.write_bytes(b"x" * 1000))
    paths = []
    for i in range(3):
        paths.append(asyncio.run(cache.get("bahce", Recording(i * 10, i * 10 + 5), source)))
        os.utime(paths[-1], (0, 1_000_000 + i))  # sıralama kesin olsun: önce indirilen daha eski
    assert not paths[0].exists() and paths[1].exists() and paths[2].exists()  # en eski silindi
    # yazılmakta olan ara dosyalara ve az önce hazırlanan büyük dosyaya dokunulmaz
    partial = tmp_path / "kapi" / "1-2.raw.mp4"
    partial.parent.mkdir()
    partial.write_bytes(b"y" * 5000)
    big = RecordingCache(tmp_path, keep=40, max_bytes=500,
                         web_ready=lambda src, dst: dst.write_bytes(b"z" * 1000))
    newest = asyncio.run(big.get("bahce", Recording(100, 105), source))
    assert newest.exists() and partial.exists()
    assert not paths[1].exists() and not paths[2].exists()


def test_session_cache_is_bounded(monkeypatch):
    import app.integrations.tapo as tapo

    monkeypatch.setattr(tapo, "_sessions", tapo.OrderedDict())
    monkeypatch.setattr(tapo, "MAX_SESSIONS", 2)
    first = tapo.get_session("10.0.0.1", "a")
    tapo.get_session("10.0.0.2", "b")
    assert tapo.get_session("10.0.0.1", "a") is first  # paylaşılır, en son kullanılan olur
    tapo.get_session("10.0.0.3", "c")  # 10.0.0.2 çıkarılır
    assert len(tapo._sessions) == 2 and tapo.get_session("10.0.0.1", "a") is first
    assert tapo.get_session("10.0.0.2", "b") is not None and len(tapo._sessions) == 2


def test_session_close_reconnects_on_next_call(fake):
    s = TapoSession("192.168.1.105", "sifre")
    clients = []
    s.new_client = lambda: clients.append(fake) or fake
    fake.close = lambda: clients.append("kapandi")
    s.call(lambda t: t)
    s.close()
    s.call(lambda t: t)
    assert clients == [fake, "kapandi", fake]


def test_compatible_copy_is_made_from_the_cached_original(tmp_path):
    from app.recording_cache import COMPATIBLE

    source, cache, rec = FakeSource(), fake_cache(tmp_path), Recording(1, 2)
    converted = asyncio.run(cache.get("bahce", rec, source, COMPATIBLE))
    assert converted.read_bytes() == b"ham+temiz+720p" and len(source.fetched) == 1
    asyncio.run(cache.get("bahce", rec, source))  # orijinal zaten var: tekrar indirilmez
    assert len(source.fetched) == 1
