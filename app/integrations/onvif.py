"""ONVIF: IP kameraların çoğunun (Hikvision, Dahua, Reolink, Tapo, Uniview ...) ortak dili.

Yalnızca gereken komutlar, standart kütüphaneyle (SOAP + WS-Security) yazıldı:
  * cihaz bilgisi ve hangi servislerin (Media, PTZ, Imaging) desteklendiği,
  * profiller ve RTSP yayın adresleri (adres elle yazılmaz, kameradan öğrenilir),
  * döndürme (PTZ), kayıtlı konumlar, gündüz/gece (IR-cut) filtresi, yeniden başlatma.
Kameranın desteklemediği servisler kendiliğinden gizlenir.
"""

from __future__ import annotations

import base64
import hashlib
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit, urlunsplit
from xml.etree import ElementTree
from xml.sax.saxutils import escape

from app.capabilities import Control, ControlState, Preset
from app.domain import AuthenticationError, DeviceError, UnsupportedError

NS = {
    "s": "http://www.w3.org/2003/05/soap-envelope",
    "tds": "http://www.onvif.org/ver10/device/wsdl",
    "trt": "http://www.onvif.org/ver10/media/wsdl",
    "tptz": "http://www.onvif.org/ver20/ptz/wsdl",
    "timg": "http://www.onvif.org/ver20/imaging/wsdl",
    "tt": "http://www.onvif.org/ver10/schema",
}
_WSSE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd"
_WSU = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd"
_DIGEST = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordDigest"
_B64 = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-soap-message-security-1.0#Base64Binary"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _find_all(root: ElementTree.Element, name: str) -> list[ElementTree.Element]:
    """Ad alanından bağımsız arama (kameralar farklı önekler kullanır)."""
    return [e for e in root.iter() if _local(e.tag) == name]


def _find(root: ElementTree.Element, name: str) -> ElementTree.Element | None:
    found = _find_all(root, name)
    return found[0] if found else None


def _text(root: ElementTree.Element | None, name: str) -> str | None:
    element = _find(root, name) if root is not None else None
    return element.text.strip() if element is not None and element.text else None


@dataclass(frozen=True)
class Profile:
    token: str
    width: int
    height: int
    video_source: str | None
    ptz: bool


class OnvifClient:
    def __init__(self, host: str, port: int, username: str, password: str, timeout: float = 6.0):
        self.host, self.port = host, int(port)
        self._username, self._password = username, password
        self._timeout = timeout
        self._clock_offset: float | None = None  # kamera saati - bu bilgisayarın saati
        self._services: dict[str, str] | None = None

    # ----- SOAP

    def _url(self, xaddr_or_path: str) -> str:
        """Kameranın bildirdiği adresin yolunu kullanır ama IP/port'u bizimkiyle değiştirir
        (kameralar bazen iç IP ya da yanlış port bildirir)."""
        path = urlsplit(xaddr_or_path).path or xaddr_or_path
        return urlunsplit(("http", f"{self.host}:{self.port}", path, "", ""))

    def _security_header(self) -> str:
        if not self._username:
            return ""
        nonce = os.urandom(16)
        created = datetime.fromtimestamp(time.time() + (self._clock_offset or 0), timezone.utc)
        created_text = created.strftime("%Y-%m-%dT%H:%M:%S.000Z")
        digest = base64.b64encode(hashlib.sha1(nonce + created_text.encode() + self._password.encode()).digest()).decode()
        return (
            f'<s:Header><Security s:mustUnderstand="1" xmlns="{_WSSE}"><UsernameToken>'
            f"<Username>{escape(self._username)}</Username>"
            f'<Password Type="{_DIGEST}">{digest}</Password>'
            f'<Nonce EncodingType="{_B64}">{base64.b64encode(nonce).decode()}</Nonce>'
            f'<Created xmlns="{_WSU}">{created_text}</Created>'
            "</UsernameToken></Security></s:Header>"
        )

    def call(self, service: str, body: str, *, auth: bool = True) -> ElementTree.Element:
        if auth and self._clock_offset is None:
            self._sync_clock()
        namespaces = " ".join(f'xmlns:{p}="{u}"' for p, u in NS.items())
        envelope = (f"<s:Envelope {namespaces}>{self._security_header() if auth else ''}"
                    f"<s:Body>{body}</s:Body></s:Envelope>")
        request = urllib.request.Request(
            self._url(self._service_url(service)), data=envelope.encode("utf-8"),
            headers={"Content-Type": "application/soap+xml; charset=utf-8"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                payload = response.read()
        except urllib.error.HTTPError as e:
            payload = e.read()
            if e.code == 401 and not payload:
                raise AuthenticationError("ONVIF: kullanıcı adı ya da şifre yanlış.") from e
        except OSError as e:
            raise DeviceError(f"ONVIF: {self.host}:{self.port} adresine ulaşılamadı ({e}).") from e
        try:
            root = ElementTree.fromstring(payload)
        except ElementTree.ParseError as e:
            raise DeviceError("ONVIF: kameranın cevabı anlaşılamadı (port yanlış olabilir).") from e
        fault = _find(root, "Fault")
        if fault is not None:
            raise self._fault_error(fault)
        return root

    @staticmethod
    def _fault_error(fault: ElementTree.Element) -> Exception:
        codes = " ".join(e.text or "" for e in _find_all(fault, "Value"))
        reason = _text(fault, "Text") or codes or "bilinmeyen hata"
        if "NotAuthorized" in codes or "NotAuthorized" in reason or "Sender not authorized" in reason:
            return AuthenticationError("ONVIF: kullanıcı adı ya da şifre yanlış.")
        if any(c in codes for c in ("ActionNotSupported", "NoSuchService", "InvalidArgVal", "NoProfile")):
            return UnsupportedError(f"ONVIF: kamera bu işlemi desteklemiyor ({reason}).")
        return DeviceError(f"ONVIF: kamera isteği reddetti ({reason}).")

    def _sync_clock(self) -> None:
        """WS-Security zaman damgası kameranın saatine göre olmalı; saat farkını kameradan öğrenir."""
        self._clock_offset = 0.0
        try:
            root = self.call("device", "<tds:GetSystemDateAndTime/>", auth=False)
            utc = _find(root, "UTCDateTime")
            if utc is not None:
                date, clock = _find(utc, "Date"), _find(utc, "Time")
                camera = datetime(
                    int(_text(date, "Year")), int(_text(date, "Month")), int(_text(date, "Day")),
                    int(_text(clock, "Hour")), int(_text(clock, "Minute")), int(_text(clock, "Second")),
                    tzinfo=timezone.utc,
                )
                self._clock_offset = camera.timestamp() - time.time()
        except (DeviceError, UnsupportedError, TypeError, ValueError):
            pass  # saat okunamazsa bilgisayarın saati kullanılır

    def _service_url(self, service: str) -> str:
        if service == "device":
            return "/onvif/device_service"
        services = self.services()
        if service not in services:
            raise UnsupportedError(f"ONVIF: kamera {service} servisini desteklemiyor.")
        return services[service]

    # ----- cihaz

    def services(self) -> dict[str, str]:
        """Desteklenen servisler -> adresleri (media, ptz, imaging)."""
        if self._services is None:
            root = self.call("device", "<tds:GetCapabilities><tds:Category>All</tds:Category></tds:GetCapabilities>")
            found = {}
            for name in ("Media", "PTZ", "Imaging"):
                element = _find(root, name)
                xaddr = _text(element, "XAddr") if element is not None else None
                if xaddr:
                    found[name.lower()] = xaddr
            self._services = found
        return self._services

    def device_info(self) -> dict[str, str]:
        root = self.call("device", "<tds:GetDeviceInformation/>")
        return {"üretici": _text(root, "Manufacturer") or "", "model": _text(root, "Model") or "",
                "firmware": _text(root, "FirmwareVersion") or ""}

    def reboot(self) -> None:
        self.call("device", "<tds:SystemReboot/>")

    # ----- yayınlar

    def profiles(self) -> list[Profile]:
        root = self.call("media", "<trt:GetProfiles/>")
        result = []
        for element in _find_all(root, "Profiles"):
            resolution = _find(element, "Resolution")
            source = _find(element, "VideoSourceConfiguration")
            result.append(Profile(
                token=element.get("token", ""),
                width=int(_text(resolution, "Width") or 0) if resolution is not None else 0,
                height=int(_text(resolution, "Height") or 0) if resolution is not None else 0,
                video_source=_text(source, "SourceToken") if source is not None else None,
                ptz=_find(element, "PTZConfiguration") is not None,
            ))
        return [p for p in result if p.token]

    def stream_uri(self, profile_token: str) -> str:
        root = self.call("media", (
            "<trt:GetStreamUri><trt:StreamSetup><tt:Stream>RTP-Unicast</tt:Stream>"
            "<tt:Transport><tt:Protocol>RTSP</tt:Protocol></tt:Transport></trt:StreamSetup>"
            f"<trt:ProfileToken>{escape(profile_token)}</trt:ProfileToken></trt:GetStreamUri>"
        ))
        uri = _text(root, "Uri")
        if not uri:
            raise DeviceError("ONVIF: kamera yayın adresini vermedi.")
        return uri

    # ----- PTZ

    def move(self, profile: str, x: float, y: float, seconds: float) -> None:
        """Sürekli hareket + dur: hemen her PTZ kameranın desteklediği yöntem."""
        self.call("ptz", (
            f"<tptz:ContinuousMove><tptz:ProfileToken>{escape(profile)}</tptz:ProfileToken>"
            f'<tptz:Velocity><tt:PanTilt x="{x:.2f}" y="{y:.2f}"/></tptz:Velocity></tptz:ContinuousMove>'
        ))
        time.sleep(seconds)
        self.call("ptz", (
            f"<tptz:Stop><tptz:ProfileToken>{escape(profile)}</tptz:ProfileToken>"
            "<tptz:PanTilt>true</tptz:PanTilt><tptz:Zoom>true</tptz:Zoom></tptz:Stop>"
        ))

    def presets(self, profile: str) -> list[Preset]:
        root = self.call("ptz", f"<tptz:GetPresets><tptz:ProfileToken>{escape(profile)}</tptz:ProfileToken></tptz:GetPresets>")
        return [Preset(p.get("token", ""), _text(p, "Name") or p.get("token", "")) for p in _find_all(root, "Preset") if p.get("token")]

    def goto_preset(self, profile: str, preset: str) -> None:
        self.call("ptz", (f"<tptz:GotoPreset><tptz:ProfileToken>{escape(profile)}</tptz:ProfileToken>"
                          f"<tptz:PresetToken>{escape(preset)}</tptz:PresetToken></tptz:GotoPreset>"))

    def save_preset(self, profile: str, name: str) -> None:
        self.call("ptz", (f"<tptz:SetPreset><tptz:ProfileToken>{escape(profile)}</tptz:ProfileToken>"
                          f"<tptz:PresetName>{escape(name)}</tptz:PresetName></tptz:SetPreset>"))

    def delete_preset(self, profile: str, preset: str) -> None:
        self.call("ptz", (f"<tptz:RemovePreset><tptz:ProfileToken>{escape(profile)}</tptz:ProfileToken>"
                          f"<tptz:PresetToken>{escape(preset)}</tptz:PresetToken></tptz:RemovePreset>"))

    # ----- görüntü ayarları

    def ir_cut_filter(self, video_source: str) -> str | None:
        root = self.call("imaging", (f"<timg:GetImagingSettings><timg:VideoSourceToken>{escape(video_source)}"
                                     "</timg:VideoSourceToken></timg:GetImagingSettings>"))
        return _text(root, "IrCutFilter")

    def set_ir_cut_filter(self, video_source: str, mode: str) -> None:
        self.call("imaging", (
            f"<timg:SetImagingSettings><timg:VideoSourceToken>{escape(video_source)}</timg:VideoSourceToken>"
            f"<timg:ImagingSettings><tt:IrCutFilter>{escape(mode)}</tt:IrCutFilter></timg:ImagingSettings>"
            "<timg:ForcePersistence>true</timg:ForcePersistence></timg:SetImagingSettings>"
        ))


# ---------------------------------------------------------------- yetenekler

DAY_NIGHT = (("AUTO", "Otomatik"), ("ON", "Hep gündüz (renkli)"), ("OFF", "Hep gece (kızılötesi)"))


class OnvifControls:
    """`ControlPanel` arayüzünün ONVIF uygulaması. Desteklenmeyen kısımlar (PTZ, IR-cut) gizlenir."""

    def __init__(self, client: OnvifClient, profile: str, video_source: str | None, ptz: bool):
        self._client, self._profile, self._source, self._ptz = client, profile, video_source, ptz

    def state(self) -> ControlState:
        state = ControlState()
        if self._ptz and "ptz" in self._client.services():
            state.ptz = True
            state.presets = self._optional(lambda: self._client.presets(self._profile)) or []
        if self._source and "imaging" in self._client.services():
            mode = self._optional(lambda: self._client.ir_cut_filter(self._source))
            if mode:
                state.controls.append(Control("day_night", "Gündüz / gece modu", "choice", mode, DAY_NIGHT, group="Görüntü"))
        state.controls.append(Control("reboot", "Kamerayı yeniden başlat", "action", group="Komutlar",
                                      confirm="Kamera yeniden başlatılsın mı? Yaklaşık 1 dakika görüntü gelmez."))
        return state

    def set(self, key: str, value: Any) -> None:
        if key != "day_night" or not self._source or value not in {v for v, _ in DAY_NIGHT}:
            raise UnsupportedError(f"Bilinmeyen ayar ya da değer: {key}={value}")
        self._client.set_ir_cut_filter(self._source, value)

    def run(self, key: str) -> None:
        if key != "reboot":
            raise UnsupportedError(f"Bilinmeyen komut: {key}")
        self._client.reboot()

    def move(self, dx: int, dy: int) -> None:
        self._require_ptz()
        sign = lambda n: (n > 0) - (n < 0)  # noqa: E731
        seconds = min(2.0, max(abs(dx), abs(dy)) / 30)  # ~30°/sn kabulüyle adım büyüklüğü
        self._client.move(self._profile, 0.5 * sign(dx), 0.5 * sign(dy), seconds)

    def goto_preset(self, preset_id: str) -> None:
        self._require_ptz()
        self._client.goto_preset(self._profile, preset_id)

    def save_preset(self, name: str) -> None:
        self._require_ptz()
        self._client.save_preset(self._profile, name)

    def delete_preset(self, preset_id: str) -> None:
        self._require_ptz()
        self._client.delete_preset(self._profile, preset_id)

    def _require_ptz(self) -> None:
        if not self._ptz:
            raise UnsupportedError("Bu kamera döndürülemiyor.")

    @staticmethod
    def _optional(read):
        try:
            return read()
        except (UnsupportedError, DeviceError) as e:
            if isinstance(e, AuthenticationError):
                raise
            return None
