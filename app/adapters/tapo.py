"""TP-Link Tapo kameralar (C200, C310, C520WS ...).

Yalnızca IP ve TP-Link hesap şifresi yeter:
  * canlı görüntü: go2rtc Tapo'nun kendi protokolüyle bağlanır (RTSP/Kamera Hesabı gerekmez),
  * ayarlar, döndürme, SD kart kayıtları: pytapo (app/integrations/tapo.py).
İsteğe bağlı Kamera Hesabı girilirse canlı görüntü RTSP'den alınır (düşük çözünürlüklü ikinci yayın da gelir).
"""

from __future__ import annotations

from typing import Any, Mapping
from urllib.parse import quote

from app.adapters.base import CameraAdapter, Field, port_is_open, rtsp_url
from app.domain import AuthenticationError, CheckResult, DeviceError, StreamQuality, ValidationError
from app.integrations.tapo import TapoControls, TapoRecordings, device_info, get_session

RTSP_PORT = 554
RTSP_HELP = (
    "Gerekmedikçe boş bırakın. Tapo uygulaması > kamera > Ayarlar > Gelişmiş Ayarlar > Kamera Hesabı'nda "
    "ayrıca oluşturulan kullanıcı; yalnızca görüntü içindir. Doldurulursa canlı görüntü RTSP ile alınır."
)


class TapoAdapter(CameraAdapter):
    kind = "tapo"
    label = "TP-Link Tapo (tüm özellikler)"
    fields = (
        Field("host", "IP adresi"),
        Field("cloud_password", "TP-Link hesap şifresi", type="password", required=False,
              help="Kameranın sahibi olan TP-Link (Tapo uygulaması) hesabının şifresi. E-posta gerekmez: Tapo uygulaması "
                   "da kameraya yerelde 'admin' kullanıcısı ve bu şifreyle bağlanır. Önce uygulamada Ben > Üçüncü Taraf "
                   "Hizmetleri > Üçüncü Taraf Uyumluluğu'nu açın."),
        Field("rtsp_username", "Kamera Hesabı kullanıcı adı", required=False, help=RTSP_HELP, advanced=True),
        Field("rtsp_password", "Kamera Hesabı şifresi", type="password", required=False, help=RTSP_HELP, advanced=True),
    )

    def validate(self, settings: Mapping[str, Any]) -> dict[str, Any]:
        clean = super().validate(settings)
        if not clean["cloud_password"] and not (clean["rtsp_username"] and clean["rtsp_password"]):
            raise ValidationError("TP-Link hesap şifresini (ya da Kamera Hesabı kullanıcı adı ve şifresini) girin.")
        return clean

    @staticmethod
    def _uses_rtsp(settings: Mapping[str, Any]) -> bool:
        return bool(settings.get("rtsp_username") and settings.get("rtsp_password"))

    def supports_talk(self, settings: Mapping[str, Any]) -> bool:
        # go2rtc'nin Tapo bağlantısı kameraya ses gönderebilir; RTSP tek yönlüdür.
        return bool(settings.get("cloud_password")) and not self._uses_rtsp(settings)

    def stream_sources(self, settings: Mapping[str, Any]) -> dict[StreamQuality, str]:
        if self._uses_rtsp(settings):
            def url(path: str) -> str:
                return rtsp_url(settings["host"], RTSP_PORT, path, settings["rtsp_username"], settings["rtsp_password"])

            return {StreamQuality.HD: url("stream1"), StreamQuality.SD: url("stream2")}
        if settings.get("cloud_password"):
            return {StreamQuality.HD: f"tapo://{quote(settings['cloud_password'], safe='')}@{settings['host']}"}
        return {}

    def endpoint(self, settings: Mapping[str, Any]) -> tuple[str, int]:
        return settings["host"], 443  # Tapo API portu

    def check(self, settings: Mapping[str, Any]) -> CheckResult:
        host = settings["host"]
        if not port_is_open(host, 443):
            return CheckResult(False, f"{host} adresindeki kameraya ulaşılamıyor (kapalı ya da IP değişmiş).")
        messages: list[str] = []
        details: dict[str, Any] = {}
        ok = True
        if settings.get("cloud_password"):
            try:
                details = device_info(get_session(host, settings["cloud_password"]))
                messages.append("TP-Link şifresi doğru, kameraya bağlanıldı.")
            except DeviceError as e:
                ok = False
                messages.append(str(e))
        if settings.get("rtsp_username"):
            if port_is_open(host, RTSP_PORT):
                messages.append("RTSP portu açık.")
            else:
                ok = False
                messages.append("Kamera Hesabı girilmiş ama RTSP portu kapalı: uygulamada Kamera Hesabının açık olduğundan emin olun.")
        return CheckResult(ok, "\n".join(messages), details)  # satır satır: her biri ayrı çevrilebilir

    def verify(self, settings: Mapping[str, Any]) -> None:
        if not settings.get("cloud_password"):
            return
        try:
            device_info(get_session(settings["host"], settings["cloud_password"]))
        except AuthenticationError as e:
            raise ValidationError(str(e)) from e
        except DeviceError:
            pass  # kamera şu an kapalı/ulaşılamıyor: şifre yanlış olduğu kesin değil, kaydetmeye engel değil

    def controls(self, settings: Mapping[str, Any]) -> TapoControls | None:
        if not settings.get("cloud_password"):
            return None
        return TapoControls(get_session(settings["host"], settings["cloud_password"]))

    def recordings(self, settings: Mapping[str, Any]) -> TapoRecordings | None:
        if not settings.get("cloud_password"):
            return None
        return TapoRecordings(get_session(settings["host"], settings["cloud_password"]))
