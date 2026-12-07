"""Uygulamayı kurar: parçaları birbirine bağlar (dependency injection) ve web sunucusunu başlatır.

Çalıştırma:  python -m app.main     (ya da scripts\\start.ps1)
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import auth_web, live_proxy
from app.api import router
from app.auth import Sessions
from app.auth_web import AuthGuard, AuthState
from app.config import PROJECT_DIR, Settings
from app.i18n import LocaleMiddleware, system_language, translate
from app.recording_cache import RecordingCache
from app.repository import CameraRepository, JsonCameraRepository, JsonViewRepository, ViewRepository
from app.service import CameraService
from app.streaming import Go2rtcServer, StreamServer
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
        await asyncio.to_thread(service.sync_streams)  # bilgileri doğrula, go2rtc'yi kayıtlı kameralarla başlat
        watcher = asyncio.create_task(_watch(service, settings.revalidate_interval))
        yield
        watcher.cancel()
        streams.stop()

    app = FastAPI(title="Kamera Paneli", lifespan=lifespan)
    app.state.settings = settings
    app.state.streams = streams
    app.state.service = service
    app.state.views = ViewService(views, repository)
    app.state.recording_cache = RecordingCache(settings.cache_dir / "recordings")
    app.state.auth = auth
    app.include_router(auth_web.router)
    app.include_router(live_proxy.router)
    app.include_router(router)
    app.mount("/", FreshStaticFiles(directory=PROJECT_DIR / "web", html=True), name="web")
    app.add_middleware(AuthGuard, auth=auth)  # şifre tanımlıysa giriş yapılmamış istekleri durdurur
    app.add_middleware(LocaleMiddleware)  # en dışta: koruma katmanının mesajları da çevrilsin
    return app


async def _watch(service: CameraService, interval: int) -> None:
    """Belirli aralıklarla kayıtlı bilgilerin hâlâ geçerli olduğunu denetler (ör. TP-Link şifresi değiştiyse
    o kameranın yayınını kapatır ki go2rtc yanlış şifreyle tekrar tekrar bağlanıp kamerayı kilitlemesin)."""
    while True:
        await asyncio.sleep(interval)
        try:
            await asyncio.to_thread(service.sync_streams)
        except Exception:  # izleme döngüsü bir hata yüzünden durmasın
            logging.getLogger(__name__).exception("Kamera doğrulaması başarısız")


def run() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = Settings()
    language = system_language(settings.language)
    shown_host = "localhost" if settings.host in ("127.0.0.1", "0.0.0.0") else settings.host
    print(translate(f"Kamera Paneli: http://{shown_host}:{settings.port}", language))
    if settings.host not in ("127.0.0.1", "localhost") and not settings.panel_password_hash:
        print(translate("UYARI: Panel ağdaki diğer cihazlara açık ama şifre tanımlı değil. "
                        "sifre-belirle.bat ile şifre koyun.", language))
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)


if __name__ == "__main__":
    run()
