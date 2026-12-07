"""Canlı yayın sunucusu.

Kameralardan gelen RTSP yayınını tarayıcıların oynatabileceği biçime (WebRTC/MSE)
go2rtc çevirir. Bu modül go2rtc'yi ayrı bir süreç olarak çalıştırır ve yayın
listesi değiştikçe ayar dosyasını yeniden yazıp süreci yeniden başlatır.

`StreamServer` bir arayüzdür: testlerde ya da ileride başka bir yayın sunucusuna
geçilirse yalnızca bu arayüzün yeni bir uygulaması yazılır.
"""

from __future__ import annotations

import json
import logging
import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path
from typing import Protocol

log = logging.getLogger(__name__)

RTSP_RESTREAM_PORT = 8554  # go2rtc'nin yayınları yeniden verdiği RTSP portu (ileride kayıt modülü için)


class StreamServer(Protocol):
    @property
    def available(self) -> bool: ...  # yayın sunucusu kurulu mu
    @property
    def running(self) -> bool: ...  # çalışıyor ve cevap veriyor mu
    @property
    def api_port(self) -> int: ...  # tarayıcının oynatıcıya bağlanacağı port
    def apply(self, streams: dict[str, str]) -> None: ...  # yayın adı -> kaynak adresi
    def stop(self) -> None: ...


class Go2rtcServer:
    def __init__(self, binary: Path, config_path: Path, listen_host: str, api_port: int, webrtc_port: int):
        self._binary = binary
        self._config_path = config_path
        self._listen_host = listen_host
        self._preferred_api_port = api_port
        self._api_port = api_port
        self._webrtc_port = webrtc_port
        self._process: subprocess.Popen | None = None
        self._lock = threading.Lock()
        # stop() sonrası (panel kapanırken) arka planda biten bir doğrulama go2rtc'yi yeniden açmasın
        self._stopped = False

    @property
    def available(self) -> bool:
        return self._binary.is_file()

    @property
    def api_port(self) -> int:
        return self._api_port

    @property
    def running(self) -> bool:
        return self._process_alive and self._api_responds()

    @property
    def _process_alive(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def _api_responds(self, timeout: float = 1.0) -> bool:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self._api_port}/api", timeout=timeout):
                return True
        except OSError:
            return False

    def build_config(self, streams: dict[str, str]) -> dict:
        return {
            "api": {"listen": f"{self._listen_host}:{self._api_port}", "origin": "*"},
            "rtsp": {"listen": f"127.0.0.1:{RTSP_RESTREAM_PORT}"},  # yeniden yayın yalnızca bu bilgisayara açık
            "webrtc": {"listen": f":{self._webrtc_port}"},
            "log": {"level": "warn"},  # panel.log şişmesin; yalnızca uyarı ve hatalar
            "streams": streams,
        }

    def apply(self, streams: dict[str, str]) -> None:
        with self._lock:
            if self._stopped:
                return
            self._stop_locked()  # önce eskisi kapansın ki portu boşalsın
            if self.available:
                self._api_port = self._pick_api_port()
            self._config_path.parent.mkdir(parents=True, exist_ok=True)
            # JSON geçerli bir YAML'dır; go2rtc bu dosyayı doğrudan okur.
            self._config_path.write_text(json.dumps(self.build_config(streams), indent=2), encoding="utf-8")
            if not self.available:
                log.warning("go2rtc bulunamadı (%s); canlı izleme çalışmayacak. README'deki kurulum adımına bakın.", self._binary)
                return
            self._process = subprocess.Popen(
                [str(self._binary), "-config", str(self._config_path)],
                cwd=self._config_path.parent,
            )
            self._wait_until_ready()
            log.info("go2rtc başlatıldı: port %d, %d yayın.", self._api_port, len(streams))

    def stop(self) -> None:
        with self._lock:
            self._stopped = True
            self._stop_locked()

    def _pick_api_port(self) -> int:
        """Ayarlanan port kullanılabiliyorsa onu, değilse işletim sisteminin verdiği boş bir portu döndürür.

        Windows'ta Hyper-V/WSL bazı port aralıklarını ayırır ve bu aralıklar her açılışta değişebilir;
        go2rtc'nin varsayılanı 1984 bu yüzden bazen açılamaz.
        """
        if _can_bind(self._listen_host, self._preferred_api_port):
            return self._preferred_api_port
        reserved = {self._webrtc_port, RTSP_RESTREAM_PORT}  # go2rtc'nin kendi kullandığı diğer portlar
        while True:
            with socket.socket() as s:
                s.bind((self._listen_host, 0))
                port = s.getsockname()[1]
            if port not in reserved:
                break
        log.warning("go2rtc için %d portu kullanılamıyor; bunun yerine %d kullanılacak.", self._preferred_api_port, port)
        return port

    def _wait_until_ready(self, timeout: float = 10.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and self._process_alive:
            if self._api_responds(timeout=0.5):
                return
            time.sleep(0.2)
        log.error("go2rtc başlatıldı ama API'si cevap vermiyor (port %d). go2rtc çıktısına bakın.", self._api_port)

    def _stop_locked(self) -> None:
        if self._process_alive:
            self._process.terminate()
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()
        self._process = None


def _can_bind(host: str, port: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False
