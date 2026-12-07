"""Uygulama ayarları. Ayarlar ekranının yazdığı `settings.env` dosyasından ya da ortam değişkenlerinden okunur.

Ayarlar ve veriler (kameralar, şifre özeti) program dosyalarının yanında değil, bu bilgisayara özel
`%LOCALAPPDATA%\\kamera-paneli` klasöründe durur: proje klasörü Google Drive gibi eşitlenen bir yerde olsa
da kamera şifreleri eşitlenmez, programı güncellemek ya da silmek ayarlara dokunmaz.
"""

from __future__ import annotations

import os
import shutil
import socket
import sys
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values, load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent.parent
_EXE = ".exe" if sys.platform == "win32" else ""


def _default_local_dir() -> Path:
    """Bu bilgisayara özel, eşitlenmeyen klasör: ayarlar, veriler, programlar, önbellek, loglar."""
    base = os.getenv("LOCALAPPDATA") or (Path.home() / ".local" / "share")
    return Path(base) / "kamera-paneli"


def _env_file() -> Path:
    """Ayarlar dosyası. ENV_FILE ile başka bir yer seçilebilir (denemeler, özel kurulumlar).

    Eski sürümlerin proje klasöründeki `.env` dosyası taşınana dek (migrate_legacy_files) o kullanılır:
    ayarların yarısı bir yerde, yarısı başka yerde olmasın.
    """
    if os.getenv("ENV_FILE"):
        return Path(os.environ["ENV_FILE"])
    new, legacy = _default_local_dir() / "settings.env", PROJECT_DIR / ".env"
    return legacy if legacy.is_file() and not new.exists() else new


def _data_dir() -> Path:
    new, legacy = _default_local_dir() / "data", PROJECT_DIR / "data"
    return legacy if legacy.is_dir() and not new.is_dir() else new


ENV_FILE = _env_file()
load_dotenv(ENV_FILE)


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
    data_dir: Path = field(default_factory=lambda: _path("DATA_DIR", _data_dir()))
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
    env_file: Path = field(default_factory=_env_file)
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


# ---------------------------------------------------------------- eski konumdan taşıma

def migrate_legacy_files(project_dir: Path = PROJECT_DIR, env_file: Path | None = None,
                         data_dir: Path | None = None, panel_running=None) -> list[str]:
    """Eski sürümler `.env` ve `data/` klasörünü proje klasöründe tutuyordu: bunlar yeni yerine taşınır.

    Eski yerde bir panel hâlâ çalışıyorsa (dosyaları açık) taşınmaz; bir sonraki açılışta taşınır.
    Yeni yerde aynı adlı dosya varsa üzerine yazılmaz. Taşınanların listesini döndürür.
    """
    env_file = env_file or (None if os.getenv("ENV_FILE") else _default_local_dir() / "settings.env")
    data_dir = data_dir or (None if os.getenv("DATA_DIR") else _default_local_dir() / "data")
    old_env, old_data = project_dir / ".env", project_dir / "data"
    if not (env_file and old_env.is_file()) and not (data_dir and old_data.is_dir()):
        return []
    if (panel_running or _panel_running)(old_env):
        return []
    moved: list[str] = []
    if env_file and old_env.is_file():
        if not env_file.exists():
            env_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(old_env, env_file)
            moved.append(str(env_file))
        _remove(old_env)  # yeni yerdeki geçerli; eşitlenen klasörde ayar kalmasın
    if data_dir and old_data.is_dir():
        data_dir.mkdir(parents=True, exist_ok=True)
        for item in old_data.iterdir():
            target = data_dir / item.name
            if not target.exists():
                shutil.copy2(item, target) if item.is_file() else shutil.copytree(item, target)
                moved.append(str(target))
            _remove(item)
        try:
            old_data.rmdir()  # boşaldıysa
        except OSError:
            pass
    if env_file and moved:
        load_dotenv(env_file)  # taşınan ayarlar bu süreçte de geçerli olsun
    return moved


def _panel_running(old_env: Path) -> bool:
    port = 8080
    if old_env.is_file():
        value = (dotenv_values(old_env).get("PORT") or "").strip()
        port = int(value) if value.isdigit() else port
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def _remove(path: Path) -> None:
    try:
        shutil.rmtree(path) if path.is_dir() else path.unlink()
    except OSError:
        pass  # ör. Drive dosyayı kilitledi: kopyası yeni yerde, eskisi kalsa da kullanılmaz
