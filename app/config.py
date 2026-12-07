"""Uygulama ayarları. Varsayılanlar `.env` dosyasıyla ya da ortam değişkenleriyle değiştirilebilir."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = Path(os.getenv("ENV_FILE") or PROJECT_DIR / ".env")  # ENV_FILE: denemeler için başka bir dosya
load_dotenv(ENV_FILE)

_EXE = ".exe" if sys.platform == "win32" else ""


def _default_local_dir() -> Path:
    """Büyük ve yeniden üretilebilir dosyalar (programlar, kayıt önbelleği) için yer.

    Proje klasörü Google Drive'da olabileceğinden bunlar eşitlenmesin diye yerel uygulama klasörüne konur.
    """
    base = os.getenv("LOCALAPPDATA") or (Path.home() / ".local" / "share")
    return Path(base) / "kamera-paneli"


def _path(name: str, default: Path) -> Path:
    value = os.getenv(name)
    path = Path(value) if value else default
    return path if path.is_absolute() else PROJECT_DIR / path


@dataclass(frozen=True)
class Settings:
    # "127.0.0.1": yalnızca bu bilgisayar. "0.0.0.0": evdeki diğer cihazlar (telefon vb.) da açabilir.
    host: str = field(default_factory=lambda: os.getenv("HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.getenv("PORT", "8080")))
    # Kameralar ve şifreleri (gizli)
    data_dir: Path = field(default_factory=lambda: _path("DATA_DIR", PROJECT_DIR / "data"))
    # go2rtc ve ffmpeg programları
    tools_dir: Path = field(default_factory=lambda: _path("TOOLS_DIR", _default_local_dir() / "bin"))
    # İzlenen SD kart kayıtlarının geçici kopyaları
    cache_dir: Path = field(default_factory=lambda: _path("CACHE_DIR", _default_local_dir() / "cache"))
    # Kayıt kopyalarının kaplayabileceği en fazla yer (GB); aşılınca en eskiler silinir
    recording_cache_max_gb: float = field(default_factory=lambda: float(os.getenv("RECORDING_CACHE_MAX_GB", "5")))
    go2rtc_api_port: int = field(default_factory=lambda: int(os.getenv("GO2RTC_API_PORT", "1984")))
    go2rtc_webrtc_port: int = field(default_factory=lambda: int(os.getenv("GO2RTC_WEBRTC_PORT", "8555")))
    # Kayıtlı bilgilerin (ör. Tapo şifresi) hâlâ geçerli olduğu kaç saniyede bir denetlensin
    revalidate_interval: int = field(default_factory=lambda: int(os.getenv("REVALIDATE_INTERVAL", "60")))
    # Komut satırı ve açılış mesajlarının dili: tr, en ya da auto (işletim sisteminin dili).
    # Arayüzün dili tarayıcıda seçilir.
    language: str = field(default_factory=lambda: os.getenv("PANEL_LANG", "auto").strip().lower())
    # Doluysa panel şifre ister (Ayarlar ekranı ya da `python -m app.auth` üretir). Boşsa şifresiz.
    panel_password_hash: str = field(default_factory=lambda: os.getenv("PANEL_PASSWORD_HASH", "").strip())
    # Ayarlar ekranının değişiklikleri yazdığı dosya
    env_file: Path = field(default_factory=lambda: ENV_FILE)
    # Bu bilgisayara özel, eşitlenmeyen dosyalar (venv, programlar, loglar)
    local_dir: Path = field(default_factory=_default_local_dir)

    @property
    def recording_cache_max_bytes(self) -> int:
        return int(self.recording_cache_max_gb * 1024**3)

    @property
    def lan_access(self) -> bool:
        return self.host not in ("127.0.0.1", "localhost", "::1")

    @property
    def session_secret_file(self) -> Path:
        return self.data_dir / "session.key"

    @property
    def go2rtc_binary(self) -> Path:
        return self.tools_dir / f"go2rtc{_EXE}"

    @property
    def cameras_file(self) -> Path:
        return self.data_dir / "cameras.json"

    @property
    def views_file(self) -> Path:
        return self.data_dir / "views.json"

    @property
    def go2rtc_config(self) -> Path:
        return self.data_dir / "go2rtc.yaml"

    def expose_tools_on_path(self) -> None:
        """pytapo kayıt indirirken ffmpeg/ffprobe'u PATH'te arar; araç klasörünü öne ekler."""
        tools = str(self.tools_dir)
        if tools not in os.environ.get("PATH", "").split(os.pathsep):
            os.environ["PATH"] = tools + os.pathsep + os.environ.get("PATH", "")
