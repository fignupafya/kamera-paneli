"""TP-Link Tapo kameraların yerel API'si (pytapo üzerinden).

Tapo uygulamasının kamerayla konuştuğu dil: ayarlar, döndürme, SD kart kayıtları.
Giriş için kullanıcı adı "admin", şifre TP-Link (Tapo uygulaması) hesabının şifresidir.

Bu modülün dışındaki kod pytapo'yu tanımaz; yalnızca `app.capabilities` arayüzlerini görür.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Iterator, TypeVar

from app.capabilities import Control, ControlState, Preset
from app.domain import AuthenticationError, DeviceError, Recording, UnsupportedError

log = logging.getLogger(__name__)

TAPO_API_USER = "admin"
T = TypeVar("T")
DOWNLOAD_TIMEOUT_BASE = 600  # saniye; kayıt indirme süresine üst sınır: bu + kaydın süresinin iki katı


# ---------------------------------------------------------------- oturum

class TapoSession:
    """Bir kameraya açık tek bir pytapo bağlantısı. Aynı anda tek istek gönderir; koparsa bir kez yeniden bağlanır.

    Şifre reddedilirse `AUTH_COOLDOWN` boyunca aynı şifreyle yeniden giriş denenmez: kamera hatalı girişlerde kilitlenir.
    """

    AUTH_COOLDOWN = 300  # saniye

    def __init__(self, host: str, cloud_password: str):
        self.host = host
        self._password = cloud_password
        self._tapo = None
        self._lock = threading.RLock()
        self._auth_failure: tuple[float, AuthenticationError] | None = None
        # Kameradan öğrenilenler (bağlantı boyunca): desteklemediği komutlar, ayarlarda çalışan okuma/yazma yolu
        self.unsupported: set[str] = set()
        self.chosen_way: dict[str, int] = {}

    def new_client(self):
        """Yeni bir pytapo bağlantısı (kayıt indirme gibi uzun işler ayrı bağlantı kullanır)."""
        try:
            from pytapo import Tapo  # isteğe bağlı bağımlılık; yalnızca gerektiğinde yüklenir
        except ImportError as e:
            raise DeviceError("pytapo kurulu değil: pip install pytapo") from e
        try:
            # retryStok=False: yanlış şifrede pytapo girişi kendiliğinden tekrar denemesin (kamera hatalı girişte kilitlenir)
            return Tapo(self.host, TAPO_API_USER, self._password, cloudPassword=self._password, retryStok=False)
        except Exception as e:  # pytapo hataları düz Exception olarak gelir
            raise device_error(e, self.host) from e

    def close(self) -> None:
        """Açık bağlantıyı kapatır. Oturum yine kullanılırsa `call` gerektiğinde yeniden bağlanır."""
        with self._lock:
            client, self._tapo = self._tapo, None
        if client is not None:
            close_client(client)

    def _login(self):
        now = time.monotonic()
        locked = _locked_until.get(self.host)
        if locked and now < locked[0]:
            raise locked[1]  # kamera kilitli: hangi şifre olursa olsun deneme (her deneme kilidi uzatabilir)
        if self._auth_failure and now - self._auth_failure[0] < self.AUTH_COOLDOWN:
            raise self._auth_failure[1]  # kameraya gitmeden aynı hatayı ver
        try:
            client = self.new_client()
        except AuthenticationError as e:
            self._auth_failure = (now, e)
            if e.retry_after:
                _locked_until[self.host] = (now + e.retry_after, e)
            raise
        self._auth_failure = None
        _locked_until.pop(self.host, None)
        return client

    def call(self, func: Callable[[Any], T]) -> T:
        with self._lock:
            for attempt in (1, 2):
                if self._tapo is None:
                    self._tapo = self._login()
                try:
                    return func(self._tapo)
                except DeviceError:
                    raise
                except Exception as e:
                    if attempt == 1 and _is_connection_problem(e):
                        log.info("Tapo bağlantısı yenileniyor (%s): %s", self.host, e)
                        self._tapo = None
                        continue
                    raise device_error(e, self.host) from e
        raise AssertionError("ulaşılamaz")


# En son kullanılanlar sonda. Kamera ekleme formunda denenen her (IP, şifre) bir oturum açar;
# sözlük sınırsız büyümesin diye en eski kullanılan oturumlar kapatılıp çıkarılır.
MAX_SESSIONS = 16
_sessions: OrderedDict[tuple[str, str], TapoSession] = OrderedDict()
_sessions_lock = threading.Lock()
# Kilitlenmiş kameralar: IP -> (kilidin biteceği an, kameranın verdiği hata)
_locked_until: dict[str, tuple[float, AuthenticationError]] = {}


def get_session(host: str, cloud_password: str) -> TapoSession:
    """Aynı kamera için oturumu paylaşır: her istekte yeniden giriş yapılmaz (kamera hatalı girişte kilitlenir)."""
    key = (host, hashlib.sha256(cloud_password.encode()).hexdigest())
    evicted: list[TapoSession] = []
    with _sessions_lock:
        session = _sessions.get(key)
        if session is None:
            session = _sessions[key] = TapoSession(host, cloud_password)
        _sessions.move_to_end(key)
        while len(_sessions) > MAX_SESSIONS:
            evicted.append(_sessions.popitem(last=False)[1])
    for old in evicted:
        # Kapatma, o oturumda süren bir isteğin bitmesini bekler; bu isteği bekletmesin.
        threading.Thread(target=old.close, daemon=True).start()
    return session


def close_client(client: Any) -> None:
    """pytapo bağlantısını ve onun için açılan olay döngüsünü kapatır (çöp toplayıcıya bırakılmaz)."""
    try:
        client.close()
    except Exception as e:  # kapanırken çıkan hata önemli değil
        log.debug("Tapo bağlantısı kapatılamadı: %s", e)
    loop = getattr(getattr(client, "asyncHandler", None), "_loop", None)
    if isinstance(loop, asyncio.AbstractEventLoop) and not loop.is_running() and not loop.is_closed():
        loop.close()


def device_error(error: Exception, host: str = "") -> DeviceError:
    """pytapo/ağ hatasını, Türkçe mesajlı ve doğru türde (şifre sorunu mu, bağlantı mı) bir hataya çevirir."""
    if _is_auth_problem(error):
        return AuthenticationError(explain(error, host), retry_after=lockout_seconds(error))
    return DeviceError(explain(error, host))


def lockout_seconds(error: Exception) -> int | None:
    """Kilit hatasında kameranın bildirdiği bekleme süresi ('Try again in 1800 seconds')."""
    match = re.search(r"(\d+)\s*sec", str(error))
    return int(match.group(1)) if match and "Suspension" in str(error) else None


def _is_auth_problem(error: Exception) -> bool:
    message = str(error)
    return any(m in message for m in ("Invalid authentication", "-40401", "Temporary Suspension", "-40404"))


def explain(error: Exception, host: str = "") -> str:
    """pytapo/ağ hatalarını kullanıcıya anlamlı Türkçe mesaja çevirir."""
    message = str(error)
    if "Invalid authentication" in message or "-40401" in message:
        # Kamera, kendi bildiği şifreyle ürettiği bir doğrulama kodu gönderir; kod girilen şifreyle tutmazsa
        # pytapo şifreyi kameraya hiç göndermeden durur. Yani kameranın içindeki şifre farklıdır.
        return (
            "Kamera bu TP-Link şifresini tanımıyor. Şifre doğruysa: Tapo uygulamasında Ben > Üçüncü Taraf Hizmetleri > "
            "Üçüncü Taraf Uyumluluğu (Third-Party Compatibility) ayarını açın; kapalıyken kamera uygulama dışından "
            "gelen girişleri reddeder. Ayrıca kamera, sahibi olan TP-Link hesabının güncel şifresini kullanır "
            "(şifre yeni değiştiyse uygulamada kamerayı bir kez açın)."
        )
    if "Temporary Suspension" in message or "-40404" in message:
        seconds = lockout_seconds(error)
        if seconds:
            until = datetime.now() + timedelta(seconds=seconds)
            wait = f"{max(1, round(seconds / 60))} dakika sonra (saat {until:%H:%M})"
        else:
            wait = "yaklaşık 30 dakika sonra"
        return (f"Çok fazla hatalı deneme: kamera girişi geçici olarak kilitledi. {wait} tekrar deneyin; "
                "o zamana kadar panel bu kameraya giriş denemez.")
    if _is_connection_problem(error):
        return f"Kameraya ulaşılamadı{f' ({host})' if host else ''}: kamera kapalı ya da IP adresi değişmiş olabilir."
    return f"Kamera isteği reddetti: {message}"


def _is_connection_problem(error: Exception) -> bool:
    text = f"{type(error).__name__} {error}".lower()
    return any(w in text for w in ("connection", "timeout", "timed out", "refused", "unreachable", "max retries"))


# ---------------------------------------------------------------- cihaz bilgisi

def device_info(session: TapoSession) -> dict[str, str]:
    info = session.call(lambda t: t.getBasicInfo())["device_info"]["basic_info"]
    return {
        "model": info.get("device_model", ""),
        "ad": info.get("device_alias", ""),
        "firmware": info.get("sw_version", ""),
    }


# ---------------------------------------------------------------- kontroller

def _on(value: Any) -> bool:
    return value is True or str(value).lower() in ("on", "1", "true")


def find_values(data: Any, key: str) -> Iterator[Any]:
    """İç içe dict/list içinde `key` anahtarının bütün değerleri (Tapo cevaplarının biçimi modele göre değişir)."""
    if isinstance(data, dict):
        for k, v in data.items():
            if k == key:
                yield v
            yield from find_values(v, key)
    elif isinstance(data, list):
        for item in data:
            yield from find_values(item, key)


def _first(data: Any, key: str) -> Any:
    return next(find_values(data, key), None)


Reader = Callable[[Any], Any]
Writer = Callable[[Any, Any], Any]


@dataclass(frozen=True)
class _Setting:
    """Bir ayar ve onu okuyup yazmanın yolları.

    Tapo modelleri aynı ayarı farklı komutlarla sunabilir; `ways` sırayla denenir, kamerada ilk
    çalışan yol kullanılır (ve hatırlanır). Hiçbiri çalışmazsa ayar o kamerada gösterilmez.
    Hangi kameranın neyi desteklediği koda yazılmaz; kameraya sorulur.
    """

    key: str
    label: str
    group: str
    ways: tuple[tuple[Reader, Writer], ...]
    options: tuple[tuple[str, str], ...] = ()  # choice
    range: tuple[int, int, int] | None = None  # (min, max, adım)

    @property
    def type(self) -> str:
        return "choice" if self.options else "range" if self.range else "toggle"


@dataclass(frozen=True)
class _Action:
    key: str
    label: str
    run: Callable[[Any], Any]
    confirm: str = ""
    needs_ptz: bool = False


def _toggle(key: str, label: str, group: str, *ways: tuple[Reader, Writer]) -> _Setting:
    return _Setting(key, label, group, ways)


def _enabled(getter: str, setter: str) -> tuple[Reader, Writer]:
    """En yaygın biçim: get...() -> {"enabled": "on"/"off"}, set...(bool)."""
    return (lambda t: _on(getattr(t, getter)()["enabled"]), lambda t, v: getattr(t, setter)(bool(v)))


def _whitelamp_on(t) -> bool:
    return int(t.getWhitelampStatus()["status"]) != 0


def _set_whitelamp(t, on: bool) -> None:
    if _whitelamp_on(t) != bool(on):  # bu komut ışığı açıp kapatır (uygulamadaki ışık düğmesi)
        t.reverseWhitelampStatus()


def _audio(t, device: str, key: str) -> Any:
    return t.getAudioConfig()["audio_config"][device][key]


SETTINGS: tuple[_Setting, ...] = (
    # Görüntü
    _toggle("privacy", "Gizlilik modu (görüntüyü kapat)", "Görüntü", _enabled("getPrivacyMode", "setPrivacyMode")),
    _Setting("night_vision", "Gece görüşü", "Görüntü",
             ((lambda t: _first(t.getNightVisionModeConfig(), "night_vision_mode"),
               lambda t, v: t.setNightVisionModeConfig(v)),),
             options=(("inf_night_vision", "Kızılötesi (siyah-beyaz)"),
                      ("wtl_night_vision", "Renkli (ışık açık)"),
                      ("md_night_vision", "Akıllı (hareket olunca renkli)"))),
    _Setting("day_night", "Gündüz / gece modu", "Görüntü",
             ((lambda t: _first(t.getDayNightModeConfig(), "inf_type"), lambda t, v: t.setDayNightMode(v)),),
             options=(("auto", "Otomatik"), ("off", "Hep gündüz"), ("on", "Hep gece"))),
    _toggle("flip", "Görüntüyü ters çevir", "Görüntü",
            (lambda t: bool(t.getImageFlipVertical()), lambda t, v: t.setImageFlipVertical(bool(v)))),
    _toggle("ldc", "Lens düzeltme", "Görüntü",
            (lambda t: bool(t.getLensDistortionCorrection()), lambda t, v: t.setLensDistortionCorrection(bool(v)))),
    # Işık
    _toggle("spotlight", "Işık (projektör)", "Işık",
            (_whitelamp_on, _set_whitelamp),
            (lambda t: t.getForceWhitelampState(), lambda t, v: t.setForceWhitelampState(bool(v)))),
    _toggle("led", "Durum ışığı (LED)", "Işık", _enabled("getLED", "setLEDEnabled")),
    # Ses
    _toggle("microphone", "Mikrofon", "Ses",
            (lambda t: not _on(_audio(t, "microphone", "mute")), lambda t, v: t.setMicrophone(mute=not v))),
    _Setting("microphone_volume", "Mikrofon seviyesi", "Ses",
             ((lambda t: int(_audio(t, "microphone", "volume")), lambda t, v: t.setMicrophone(volume=int(v))),),
             range=(0, 100, 5)),
    _Setting("speaker_volume", "Hoparlör seviyesi", "Ses",
             ((lambda t: int(_audio(t, "speaker", "volume")), lambda t, v: t.setSpeakerVolume(int(v))),),
             range=(0, 100, 5)),
    _toggle("record_audio", "Kayıtlara sesi ekle", "Ses",
            (lambda t: _on(t.getAudioConfig()["audio_config"]["record_audio"]["enabled"]),
             lambda t, v: t.setRecordAudio(bool(v)))),
    # Algılama
    _toggle("motion", "Hareket algılama", "Algılama", _enabled("getMotionDetection", "setMotionDetection")),
    _toggle("person", "Kişi algılama", "Algılama", _enabled("getPersonDetection", "setPersonDetection")),
    _toggle("vehicle", "Araç algılama", "Algılama", _enabled("getVehicleDetection", "setVehicleDetection")),
    _toggle("pet", "Evcil hayvan algılama", "Algılama", _enabled("getPetDetection", "setPetDetection")),
    _toggle("tamper", "Kurcalama algılama", "Algılama", _enabled("getTamperDetection", "setTamperDetection")),
    _toggle("auto_track", "Otomatik takip (hareketi izle)", "Algılama", _enabled("getAutoTrackTarget", "setAutoTrackTarget")),
    _toggle("alarm", "Algılamada siren / ışıkla uyar", "Algılama", _enabled("getAlarm", "setAlarm")),
    # Bildirim
    _toggle("notifications", "Telefona bildirim gönder", "Bildirim",
            (lambda t: _on(t.getNotificationsEnabled()["notification_enabled"]),
             lambda t, v: t.setNotificationsEnabled(notificationsEnabled=bool(v)))),
)

ACTIONS: tuple[_Action, ...] = (
    _Action("siren_start", "Sireni çal", lambda t: t.startManualAlarm()),
    _Action("siren_stop", "Sireni sustur", lambda t: t.stopManualAlarm()),
    _Action("calibrate", "Motoru kalibre et", lambda t: t.calibrateMotor(),
            confirm="Kamera tam tur dönüp konumunu sıfırlayacak. Devam edilsin mi?", needs_ptz=True),
    _Action("reboot", "Kamerayı yeniden başlat", lambda t: t.reboot(),
            confirm="Kamera yeniden başlatılsın mı? Yaklaşık 1 dakika görüntü gelmez."),
)
_SETTINGS = {s.key: s for s in SETTINGS}
_ACTIONS = {a.key: a for a in ACTIONS}

# Kameranın "bu komutu desteklemiyorum" cevapları
_UNSUPPORTED = ("-40106", "UNSUPPORTED_METHOD", "-40210", "-40101", "METHOD_DO_NOT_EXIST", "not supported", "does not exist")


def is_unsupported(error: Exception) -> bool:
    return any(marker in str(error) for marker in _UNSUPPORTED)


class _RememberingReads:
    """pytapo nesnesinin önüne konur: get...() cevaplarını (ve hatalarını) bir okuma turu boyunca hatırlar."""

    def __init__(self, tapo: Any, memory: dict):
        self._tapo, self._memory = tapo, memory

    def __getattr__(self, name: str):
        target = getattr(self._tapo, name)
        if not name.startswith("get"):
            return target

        def remembered(*args):
            key = (name, args)
            if key not in self._memory:
                try:
                    self._memory[key] = (True, target(*args))
                except Exception as e:  # noqa: BLE001 - hata da hatırlanır, kamera tekrar sorulmaz
                    self._memory[key] = (False, e)
            ok, result = self._memory[key]
            if not ok:
                raise result
            return result

        return remembered


class TapoControls:
    """`ControlPanel` arayüzünün Tapo uygulaması. Neyin desteklendiğini kameraya sorarak öğrenir."""

    def __init__(self, session: TapoSession):
        self._session = session
        self._reads: dict = {}

    def state(self) -> ControlState:
        state = ControlState()
        self._reads = {}  # bu okuma turunda aynı sorgu tekrar kameraya gitmesin (ör. ses ayarlarının hepsi tek sorgu)
        for setting in SETTINGS:
            value = self._read(setting)
            if value is None:  # kamera desteklemiyor
                continue
            options = setting.options
            if options and value not in {v for v, _ in options}:
                options = options + ((value, str(value)),)
            low, high, step = setting.range or (0, 100, 1)
            state.controls.append(Control(setting.key, setting.label, setting.type, value, options,
                                          group=setting.group, min=low, max=high, step=step))
        presets = self._try(lambda t: t.getPresets())
        state.ptz = presets is not None
        state.presets = [Preset(str(pid), str(name)) for pid, name in (presets or {}).items()]
        state.controls += [
            Control(a.key, a.label, "action", confirm=a.confirm, group="Komutlar")
            for a in ACTIONS
            if (state.ptz or not a.needs_ptz) and a.key not in self._session.unsupported
        ]
        return state

    def set(self, key: str, value: Any) -> None:
        setting = _SETTINGS.get(key)
        if setting is None:
            raise UnsupportedError(f"Bilinmeyen ayar: {key}")
        if setting.options and value not in {v for v, _ in setting.options}:
            raise UnsupportedError(f"'{setting.label}' için geçersiz değer: {value}")
        if setting.range and not setting.range[0] <= int(value) <= setting.range[1]:
            raise UnsupportedError(f"'{setting.label}' {setting.range[0]}-{setting.range[1]} arasında olmalı.")
        ways = setting.ways
        if key in self._session.chosen_way:  # durum okunurken çalıştığı görülen yol
            ways = (ways[self._session.chosen_way[key]],)
        last_error: Exception | None = None
        for _, write in ways:
            try:
                self._session.call(lambda t: write(t, value))
                return
            except DeviceError as e:
                if isinstance(e, AuthenticationError) or not is_unsupported(e):
                    raise
                last_error = e
        raise UnsupportedError(f"Bu kamera '{setting.label}' ayarını desteklemiyor.") from last_error

    def run(self, key: str) -> None:
        action = _ACTIONS.get(key)
        if action is None:
            raise UnsupportedError(f"Bilinmeyen komut: {key}")
        try:
            self._session.call(action.run)
        except DeviceError as e:
            if isinstance(e, AuthenticationError) or not is_unsupported(e):
                raise
            self._session.unsupported.add(key)  # düğme bu kamerada bir daha gösterilmez
            raise UnsupportedError(f"Bu kamera '{action.label}' komutunu desteklemiyor; düğme kaldırıldı.") from e

    def _read(self, setting: _Setting) -> Any:
        """Ayarın değerini okur; desteklenmiyorsa None. Çalışan yolu hatırlar."""
        for index, (read, _) in enumerate(setting.ways):
            value = self._try(lambda t, read=read: read(_RememberingReads(t, self._reads)))
            if value is not None:
                self._session.chosen_way[setting.key] = index
                return value
        return None

    def move(self, dx: int, dy: int) -> None:
        self._session.call(lambda t: t.moveMotor(dx, dy))

    def goto_preset(self, preset_id: str) -> None:
        self._session.call(lambda t: t.setPreset(preset_id))

    def save_preset(self, name: str) -> None:
        self._session.call(lambda t: t.savePreset(name))

    def delete_preset(self, preset_id: str) -> None:
        self._session.call(lambda t: t.deletePreset(preset_id))

    def _try(self, read: Callable[[Any], Any]) -> Any:
        try:
            return self._session.call(read)
        except AuthenticationError:
            raise  # şifre sorunu: tek tek ayarları denemek kilitlenmeye yol açar
        except DeviceError as e:
            if "ulaşılamadı" in str(e):
                raise  # kamera kapalı: tek tek ayarları denemenin anlamı yok
            log.debug("Tapo ayarı okunamadı: %s", e)
            return None


# ---------------------------------------------------------------- SD kart kayıtları

class TapoRecordings:
    """`RecordingSource` arayüzünün Tapo uygulaması.

    Kamera zamanları kendi saatine göre verir; pytapo'nun `getTimeCorrection` farkı eklenerek
    gerçek (UTC epoch) zamana çevrilir.
    """

    def __init__(self, session: TapoSession):
        self._session = session

    def _correction(self) -> int:
        return int(self._session.call(lambda t: t.getTimeCorrection()) or 0)

    def days(self) -> list[date]:
        data = self._session.call(lambda t: t.getRecordingsList())
        days = {datetime.strptime(str(d), "%Y%m%d").date() for d in find_values(data, "date")}
        return sorted(days, reverse=True)

    def recordings(self, day: date) -> list[Recording]:
        correction = self._correction()
        data = self._session.call(lambda t: t.getRecordings(day.strftime("%Y%m%d")))
        items = {
            Recording(int(entry["startTime"]) + correction, int(entry["endTime"]) + correction)
            for entry in _entries_with(data, "startTime", "endTime")
        }
        return sorted(items, key=lambda r: r.start)

    async def fetch(self, recording: Recording, destination: Path) -> None:
        """Kaydı kameradan MP4 olarak indirir (ffmpeg gerekir). Uygulamanın 'indir' komutuyla aynı yol."""
        from pytapo.media_stream.downloader import Downloader

        # pytapo'nun eşzamanlı çağrıları kendi olay döngüsünü çalıştırır; web sunucusunun döngüsü içinden
        # çağrılırsa "another loop is running" hatası verir. Bu yüzden hazırlık ayrı iş parçacığında yapılır.
        client, correction = await asyncio.to_thread(self._download_client)
        try:
            await self._download(Downloader, client, correction, recording, destination)
        finally:
            await asyncio.to_thread(close_client, client)

    async def _download(self, Downloader: Any, client: Any, correction: int, recording: Recording,
                        destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        downloader = Downloader(
            client,
            recording.start - correction,
            recording.end - correction,
            correction,
            outputDirectory=str(destination.parent),
            fileName=destination.name,
            output="mp4",
            method="download",
        )
        status: dict[str, Any] = {}
        # Veri gelmezse pytapo kendisi vazgeçer (stall_timeout); bu da toplam süreye üst sınır koyar.
        deadline = asyncio.timeout(DOWNLOAD_TIMEOUT_BASE + 2 * recording.duration)
        try:
            async with deadline:
                async for status in downloader.download():
                    pass
        except TimeoutError as e:
            if deadline.expired():
                raise DeviceError("İşlem zamanında bitmedi.") from e
            raise device_error(e, self._session.host) from e
        except RuntimeError as e:
            if "ffmpeg" in str(e).lower():
                raise DeviceError("Kayıt izlemek için ffmpeg gerekli. scripts\\install-tools.ps1 ile kurun.") from e
            raise device_error(e, self._session.host) from e
        except Exception as e:
            raise device_error(e, self._session.host) from e
        if status.get("currentAction") == "Recording in progress":
            raise DeviceError("Bu kayıt hâlâ sürüyor; bir dakika sonra tekrar deneyin.")
        if not destination.is_file():
            raise DeviceError("Kayıt indirilemedi (kamera veri göndermedi).")

    def _download_client(self) -> tuple[Any, int]:
        """İndirme için ayrı bağlantı (uzun iş) + kamera saat farkı.

        Downloader, istek kurarken getUserID'yi olay döngüsünün içinden eşzamanlı çağırır; değer burada
        önceden alınıp pytapo'nun önbelleğine konur ki o çağrı ağa gitmesin.
        """
        client = self._session.new_client()
        try:
            correction = int(client.getTimeCorrection() or 0)
            client.getUserID()
        except Exception as e:
            close_client(client)
            raise device_error(e, self._session.host) from e
        return client, correction


def _entries_with(data: Any, *keys: str) -> Iterator[dict]:
    if isinstance(data, dict):
        if all(k in data for k in keys):
            yield data
        else:
            for v in data.values():
                yield from _entries_with(v, *keys)
    elif isinstance(data, list):
        for item in data:
            yield from _entries_with(item, *keys)
