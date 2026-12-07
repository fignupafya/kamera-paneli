"""Uygulamayı kurar: parçaları birbirine bağlar (dependency injection) ve web sunucusunu başlatır.

Çalıştırma:  python -m app.main     (ya da scripts\\start.ps1)
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import sys
import threading
from collections import Counter
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import auth_web, control_api, live_proxy, settings_api
from app.api import router
from app.auth import Sessions
from app.auth_web import AuthGuard, AuthState
from app.config import PROJECT_DIR, Settings, migrate_legacy_files
from app.i18n import LocaleMiddleware, system_language, translate
from app.recording_cache import RecordingCache
from app.repository import CameraRepository, JsonCameraRepository, JsonViewRepository, ViewRepository
from app.service import CameraService
from app.streaming import Go2rtcServer, StreamServer
from app.system import HANDOVER_EXIT, SystemIntegration
from app.views import ViewService

# go2rtc'nin API'si yalnızca bu bilgisayara açıktır; tarayıcı canlı görüntüyü panel üzerinden alır (live_proxy).
GO2RTC_HOST = "127.0.0.1"


class FreshStaticFiles(StaticFiles):
    """Arayüz dosyaları her açılışta sunucuya sorulur (değişmediyse 304 döner, yeniden indirilmez).

    Böylece panel güncellendikten sonra tarayıcı eski JavaScript'i önbellekten kullanmaz.
    """

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


def create_app(
    settings: Settings | None = None,
    repository: CameraRepository | None = None,
    streams: StreamServer | None = None,
    views: ViewRepository | None = None,
    system: SystemIntegration | None = None,
    control_token: str | None = None,
) -> FastAPI:
    settings = settings or Settings()
    settings.expose_tools_on_path()
    repository = repository or JsonCameraRepository(settings.cameras_file)
    views = views or JsonViewRepository(settings.views_file)
    streams = streams or Go2rtcServer(
        binary=settings.go2rtc_binary,
        config_path=settings.go2rtc_config,
        listen_host=GO2RTC_HOST,
        api_port=settings.go2rtc_api_port,
        webrtc_port=settings.go2rtc_webrtc_port,
    )
    service = CameraService(repository, streams)
    password_hash = settings.panel_password_hash
    auth = AuthState(password_hash, Sessions(password_hash, settings.session_secret_file) if password_hash else None)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # go2rtc kayıtlı kameralarla başlar; kameralara istek gitmez (yayınlar biri izleyince açılır).
        await asyncio.to_thread(service.sync_streams)
        watcher = asyncio.create_task(_watch(service, app.state.viewers, settings.revalidate_interval))
        yield
        watcher.cancel()
        # İptal tamamlansın diye görev beklenir. İş parçacığında süren bir sync_streams yine de sonradan
        # bitebilir; go2rtc'yi yeniden açmasın diye Go2rtcServer stop() sonrası apply()'ı yok sayar.
        with contextlib.suppress(asyncio.CancelledError):
            await watcher
        streams.stop()

    app = FastAPI(title="Kamera Paneli", lifespan=lifespan)
    app.state.settings = settings
    app.state.streams = streams
    app.state.service = service
    app.state.viewers = Counter()  # kamera id -> şu an canlı izleyen bağlantı sayısı (live_proxy)
    app.state.views = ViewService(views, repository)
    app.state.recording_cache = RecordingCache(settings.cache_dir / "recordings",
                                               max_bytes=settings.recording_cache_max_bytes)
    app.state.auth = auth
    app.state.system = system or SystemIntegration(settings)
    app.state.restart_requested = False
    # run() bunu gerçek yeniden başlatmayla değiştirir (ayarlar ekranında port/ağ değişince)
    app.state.request_restart = lambda: setattr(app.state, "restart_requested", True)
    app.state.handover_requested = False
    app.state.request_handover = lambda: setattr(app.state, "handover_requested", True)
    app.state.stop_requested = False
    app.state.request_stop = lambda: setattr(app.state, "stop_requested", True)
    app.state.control_token = control_token  # simgenin "yeniden başlat / kapat" anahtarı (control_api)
    app.include_router(auth_web.router)
    app.include_router(control_api.router)
    app.include_router(live_proxy.router)
    app.include_router(settings_api.router)
    app.include_router(router)
    app.mount("/", FreshStaticFiles(directory=PROJECT_DIR / "web", html=True), name="web")
    app.add_middleware(AuthGuard, auth=auth)  # şifre tanımlıysa giriş yapılmamış istekleri durdurur
    app.add_middleware(LocaleMiddleware)  # en dışta: koruma katmanının mesajları da çevrilsin
    return app


async def _watch(service: CameraService, viewers: Counter, interval: int) -> None:
    """İzlenen kameraların bilgilerini belirli aralıklarla denetler (ör. TP-Link şifresi değiştiyse o kameranın
    yayınını kapatır ki go2rtc yanlış şifreyle tekrar tekrar bağlanıp kamerayı kilitlemesin).
    Kimse izlemiyorsa kameralara hiç istek gönderilmez."""
    while True:
        await asyncio.sleep(interval)
        for camera_id in [c for c, n in viewers.items() if n > 0]:
            try:
                await asyncio.to_thread(service.ensure_valid, camera_id, interval * 0.9)
            except Exception:  # izleme döngüsü bir hata (ör. silinmiş kamera) yüzünden durmasın
                logging.getLogger(__name__).exception("Kamera doğrulaması başarısız")


def run() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    for moved in migrate_legacy_files():  # eski sürümün proje klasöründeki ayarları ve verileri
        logging.getLogger(__name__).info("Yeni yerine taşındı: %s", moved)
    control_token = control_api.create_token(Settings().local_dir)  # simge bununla yeniden başlatır / kapatır
    while True:  # ayarlar ekranı port/ağ değiştirince süreç kapanmadan yeni ayarlarla yeniden başlar
        settings = Settings()
        language = system_language(settings.language)
        shown_host = "localhost" if settings.host in ("127.0.0.1", "0.0.0.0") else settings.host
        print(translate(f"Kamera Paneli: http://{shown_host}:{settings.port}", language), flush=True)
        if settings.lan_access and not settings.panel_password_hash:
            print(translate("UYARI: Panel ağdaki diğer cihazlara açık ama şifre tanımlı değil. "
                            "Ayarlar'dan şifre koyun.", language), flush=True)
        app = create_app(settings, control_token=control_token)
        # açık canlı görüntü bağlantıları kapanmayı bekletmesin
        server = uvicorn.Server(uvicorn.Config(app, host=settings.host, port=settings.port,
                                               timeout_graceful_shutdown=3, access_log=False))

        def restart(app=app, server=server):
            app.state.restart_requested = True
            threading.Timer(0.5, setattr, args=(server, "should_exit", True)).start()  # önce cevap gitsin

        def handover(app=app, server=server):
            app.state.handover_requested = True
            threading.Timer(0.5, setattr, args=(server, "should_exit", True)).start()

        def stop(app=app, server=server):
            app.state.stop_requested = True
            threading.Timer(0.5, setattr, args=(server, "should_exit", True)).start()

        app.state.request_restart = restart
        app.state.request_handover = handover
        app.state.request_stop = stop
        server.run()
        if app.state.handover_requested:
            sys.exit(HANDOVER_EXIT)  # simge de kapansın; panel artık açılışta başlayan görevle çalışıyor
        if app.state.stop_requested or not app.state.restart_requested:
            break  # çıkış kodu 0: Görev Zamanlayıcı paneli yeniden açmaz
        _reload_env(settings.env_file)


# Ayarlar ekranının yazdığı değerler: .env'den silinmişse ortamdan da silinir
_MANAGED_KEYS = ("HOST", "PORT", "PANEL_PASSWORD_HASH")


def _reload_env(env_file) -> None:
    from dotenv import dotenv_values

    values = dotenv_values(env_file) if env_file.is_file() else {}
    for key, value in values.items():
        if value is not None:
            os.environ[key] = value
    for key in _MANAGED_KEYS:
        if key not in values:
            os.environ.pop(key, None)


if __name__ == "__main__":
    run()
