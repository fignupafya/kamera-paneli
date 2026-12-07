"""Bildirim alanı (saatin yanı) simgesi: paneli pencere açmadan arka planda çalıştırır.

start.bat bunu `pythonw -m app.tray` ile açar. Panelin kendisi ayrı bir süreçte, görünmez bir konsolla
çalışır; böylece onun açtığı go2rtc ve ffmpeg de pencere açmaz. Çıktı %LOCALAPPDATA%\\kamera-paneli\\logs'a
yazılır. Simgeden panel açılır, yeniden başlatılır ya da kapatılır. Panel beklenmedik şekilde kapanırsa
simge bunu bildirir ve paneli yeniden açar.

Ayarlar'da "bilgisayar açılınca" seçiliyse panel Görev Zamanlayıcı'nın başlattığı arka plan sürecidir ve
masaüstüne simge koyamaz. O zaman oturum açınca bu simge yine çıkar ama kendi panelini açmaz: arkadaki
panele bağlanır (paneli açar, durumunu gösterir, gerekirse güvenlik duvarı izni ister).
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import urllib.request
import webbrowser
from pathlib import Path

from app.config import PROJECT_DIR, Settings, _default_local_dir, migrate_legacy_files
from app.i18n import system_language, translate
from app.control_api import TOKEN_HEADER, read_token
from app.system import HANDOVER_EXIT, SystemIntegration

CREATE_NO_WINDOW = 0x08000000  # Windows: alt süreç görünmez bir konsolla açılsın
CREATE_SUSPENDED = 0x00000004
RESTART_DELAY = 10  # saniye
WATCH_INTERVAL = 15  # saniye: arka plandaki panelin durumu bu aralıkla yoklanır
# Arka plandaki panel simgeden kapatıldı: bir sonraki açılışa dek simge kendi panelini açar (start.ps1 siler)
STOPPED_FLAG = "background-stopped"


class ProcessGroup:
    """Windows iş nesnesi (job): panel ve onun açtığı her süreç (go2rtc, ffmpeg) tek grupta toplanır.

    Panel çökse bile arkada sahipsiz go2rtc kalmaz; bu simge uygulaması kapanınca (hatta zorla
    kapatılsa bile) grubun tamamı Windows tarafından kapatılır.
    """

    def __init__(self):
        import ctypes
        from ctypes import wintypes

        class IoCounters(ctypes.Structure):
            _fields_ = [(n, ctypes.c_ulonglong) for n in ("r", "w", "o", "rb", "wb", "ob")]

        class BasicLimits(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class ExtendedLimits(ctypes.Structure):
            _fields_ = [("Basic", BasicLimits), ("Io", IoCounters), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        self._handle = self._kernel32.CreateJobObjectW(None, None)
        limits = ExtendedLimits()
        limits.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        self._kernel32.SetInformationJobObject(wintypes.HANDLE(self._handle), 9, ctypes.byref(limits),
                                               ctypes.sizeof(limits))
        self._ntdll = ctypes.WinDLL("ntdll")

    def add_suspended(self, process: subprocess.Popen) -> None:
        """CREATE_SUSPENDED ile açılmış süreci gruba ekleyip başlatır (alt süreç açmadan önce gruba girsin)."""
        from ctypes import wintypes

        handle = wintypes.HANDLE(int(process._handle))
        self._kernel32.AssignProcessToJobObject(wintypes.HANDLE(self._handle), handle)
        self._ntdll.NtResumeProcess(handle)

    def kill_all(self) -> None:
        from ctypes import wintypes

        self._kernel32.TerminateJobObject(wintypes.HANDLE(self._handle), 1)


def icon_image(size: int = 64):
    """Mavi zemin üzerinde beyaz kamera."""
    from PIL import Image, ImageDraw

    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    s = size / 64
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=14 * s, fill=(79, 140, 255, 255))
    draw.rounded_rectangle((10 * s, 20 * s, 42 * s, 46 * s), radius=5 * s, fill="white")  # gövde
    draw.polygon([(42 * s, 30 * s), (55 * s, 22 * s), (55 * s, 44 * s), (42 * s, 36 * s)], fill="white")  # mercek
    draw.ellipse((15 * s, 26 * s, 23 * s, 34 * s), fill=(79, 140, 255, 255))  # kayıt ışığı
    return image


def panel_answers(port: int, timeout: float = 1.0) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/auth/status", timeout=timeout):
            return True
    except Exception:
        return False


def current_port(settings: Settings) -> int:
    """Port Ayarlar ekranından değişmiş olabilir: her seferinde .env'den okunur."""
    from dotenv import dotenv_values

    value = dotenv_values(settings.env_file).get("PORT") if settings.env_file.is_file() else None
    return int(value) if value and value.strip().isdigit() else settings.port


def current_lan_access(settings: Settings) -> bool:
    from dotenv import dotenv_values

    value = dotenv_values(settings.env_file).get("HOST") if settings.env_file.is_file() else None
    return (value or settings.host).strip() not in ("127.0.0.1", "localhost", "::1")


class TrayApp:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or Settings()
        language = system_language(self.settings.language)
        self.say = lambda text: translate(text, language)
        self.open_browser_on_start = True
        self.logs = _default_local_dir() / "logs"
        self.process: subprocess.Popen | None = None
        self.quitting = False
        self.lock = threading.Lock()
        self.icon = None
        self.group: ProcessGroup | None = None
        # True: panel açılışta görevle başladı (arka planda); bu simge yalnızca ona bağlanır
        self.attached = False
        self.system = SystemIntegration(self.settings)
        self.firewall_missing = False
        self._warned_firewall = False

    # ------------------------------------------------------------------ panel süreci

    def start_panel(self) -> None:
        with self.lock:
            if self.quitting or (self.process and self.process.poll() is None):
                return
            self.logs.mkdir(parents=True, exist_ok=True)
            python = Path(sys.executable).with_name("python.exe")  # pythonw değil: görünmez konsol için
            if not python.is_file():
                python = Path(sys.executable)
            log = open(self.logs / "panel.log", "w", encoding="utf-8")  # her açılışta baştan
            windows = os.name == "nt"
            self.process = subprocess.Popen(
                [str(python), "-m", "app.main"], cwd=PROJECT_DIR, stdout=log, stderr=subprocess.STDOUT,
                env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"},
                creationflags=(CREATE_NO_WINDOW | CREATE_SUSPENDED) if windows else 0,
            )
            log.close()  # alt süreç kendi kopyasını kullanır
            if windows:
                self.group = self.group or ProcessGroup()
                self.group.add_suspended(self.process)
            process = self.process
        threading.Thread(target=self._watch, args=(process,), daemon=True).start()

    def stop_panel(self) -> None:
        with self.lock:
            process, self.process = self.process, None
        if self.group:  # venv'in python.exe'si gerçek python'u, o da go2rtc'yi açar: hepsi birlikte kapansın
            self.group.kill_all()
        if not process or process.poll() is not None:
            return
        if not self.group:
            process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()

    def _watch(self, process: subprocess.Popen) -> None:
        process.wait()
        with self.lock:
            unexpected = not self.quitting and self.process is process
        if not unexpected:
            return
        if process.returncode == HANDOVER_EXIT:  # Ayarlar: panel artık açılışta başlayan görevle çalışıyor
            self.quit()
            return
        if self.group:
            self.group.kill_all()  # sahipsiz kalan go2rtc portları tutmasın
        self._title(self.say("Kamera Paneli: durdu, yeniden başlatılıyor…"))
        self._notify(self.say("Panel beklenmedik şekilde kapandı; yeniden başlatılıyor. Ayrıntılar log dosyasında."))
        threading.Timer(RESTART_DELAY, self._restart_after_crash, args=(process,)).start()

    def _restart_after_crash(self, crashed: subprocess.Popen) -> None:
        with self.lock:
            if self.quitting or self.process is not crashed:
                return
            self.process = None
        self.start_panel()
        self._wait_and_mark_ready(open_browser=False)

    def _wait_and_mark_ready(self, open_browser: bool) -> None:
        for _ in range(60):
            if self.quitting:
                return
            if panel_answers(self.port):
                self._title(self.say("Kamera Paneli: çalışıyor") + f" ({self.url})")
                if open_browser:
                    webbrowser.open(self.url)
                return
            with self.lock:
                if self.process is None or self.process.poll() is not None:
                    return  # açılamadı; _watch bildirir
            threading.Event().wait(1)

    # ------------------------------------------------------------------ simge

    def _title(self, text: str) -> None:
        if self.icon:
            self.icon.title = text[:127]  # Windows sınırı

    def _notify(self, text: str) -> None:
        try:
            if self.icon:
                self.icon.notify(text, self.say("Kamera Paneli"))
        except Exception:
            pass  # bildirim desteklenmiyorsa sorun değil

    @property
    def port(self) -> int:
        return current_port(self.settings)

    @property
    def url(self) -> str:
        return f"http://localhost:{self.port}"

    def open_panel(self, *_):
        webbrowser.open(self.url)

    def open_logs(self, *_):
        self.logs.mkdir(parents=True, exist_ok=True)
        os.startfile(self.logs) if os.name == "nt" else webbrowser.open(self.logs.as_uri())

    def restart(self, *_):
        def work():  # menü donmasın diye ayrı iş parçacığında
            self._title(self.say("Kamera Paneli: yeniden başlatılıyor…"))
            self.stop_panel()
            self.start_panel()
            self._wait_and_mark_ready(open_browser=False)

        threading.Thread(target=work, daemon=True).start()

    def quit(self, *_):
        self.quitting = True
        self.stop_panel()
        if self.icon:
            self.icon.stop()

    # ------------------------------------------------------------------ arka plandaki panele bağlı simge

    def check_background_panel(self) -> None:
        """Arka plandaki panelin durumunu simgenin yazısına yansıtır; ağ erişimi açık ama güvenlik duvarı bu
        portu geçirmiyorsa (ör. port arka plandayken değişti) bunu bildirir ve menüde izin seçeneği açar."""
        port = self.port
        if panel_answers(port):
            self._title(self.say("Kamera Paneli: arka planda çalışıyor") + f" ({self.url})")
        else:
            self._title(self.say("Kamera Paneli: arka plandaki panel yanıt vermiyor"))
        missing = current_lan_access(self.settings) and not self.system.firewall_allows(port)
        self.firewall_missing = missing
        if missing and not self._warned_firewall:
            self._warned_firewall = True
            self._notify(self.say("Diğer cihazlar panele bağlanamaz: güvenlik duvarı bu portu geçirmiyor. "
                                  "Simgeye sağ tıklayıp \"Ağ erişimine izin ver\"i seçin."))
        if self.icon:
            self.icon.update_menu()

    def allow_network(self, *_):
        def work():
            try:
                self.system.ensure_firewall(self.port)
            except Exception as error:  # ör. onay verilmedi
                self._notify(self.say(str(error)))
            self._warned_firewall = False
            self.check_background_panel()

        threading.Thread(target=work, daemon=True).start()

    def _watch_background(self) -> None:
        while not self.quitting:
            try:
                self.check_background_panel()
            except Exception:
                pass  # durum yoklaması simgeyi düşürmesin
            threading.Event().wait(WATCH_INTERVAL)

    def _control(self, action: str) -> bool:
        """Arka plandaki panele "restart" ya da "stop" der (control_api; yalnızca bu bilgisayardan, anahtarla)."""
        token = read_token(self.settings.local_dir)
        if not token:
            return False
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/control/{action}", data=b"",
                                         method="POST", headers={TOKEN_HEADER: token})
        try:
            with urllib.request.urlopen(request, timeout=5):
                return True
        except Exception:
            return False

    def restart_background(self, *_):
        def work():
            self._title(self.say("Kamera Paneli: yeniden başlatılıyor…"))
            if not self._control("restart"):
                self._notify(self.say("Arka plandaki panele ulaşılamadı."))
            threading.Event().wait(3)
            self.check_background_panel()

        threading.Thread(target=work, daemon=True).start()

    def stop_background(self, *_):
        """Arka plandaki paneli kapatır, simge de kapanır. Panel bir sonraki açılışta yine başlar; o zamana
        dek start.bat / kısayol paneli simgeyle (bu oturumda) açar."""
        self._control("stop")
        flag = self.settings.local_dir / STOPPED_FLAG
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.write_text("Arka plandaki panel simgeden kapatıldı.\n", encoding="utf-8")
        self.quitting = True
        if self.icon:
            self.icon.stop()

    def _menu(self):
        import pystray

        if self.attached:  # panel arka planda görevle çalışıyor: simge ona bağlanır
            return pystray.Menu(
                pystray.MenuItem(self.say("Paneli aç"), self.open_panel, default=True),
                pystray.MenuItem(self.say("Ağ erişimine izin ver"), self.allow_network,
                                 visible=lambda item: self.firewall_missing),
                pystray.MenuItem(self.say("Yeniden başlat"), self.restart_background),
                pystray.MenuItem(self.say("Log dosyaları"), self.open_logs),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(self.say("Paneli kapat"), self.stop_background),
            )
        return pystray.Menu(
            pystray.MenuItem(self.say("Paneli aç"), self.open_panel, default=True),  # simgeye tıklayınca
            pystray.MenuItem(self.say("Yeniden başlat"), self.restart),
            pystray.MenuItem(self.say("Log dosyaları"), self.open_logs),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(self.say("Paneli kapat"), self.quit),
        )

    def run(self) -> None:
        import pystray

        self.icon = pystray.Icon("kamera-paneli", icon_image(), self.say("Kamera Paneli: açılıyor…"), self._menu())

        def setup(icon):
            icon.visible = True
            if self.attached:
                if self.open_browser_on_start and panel_answers(self.port):
                    webbrowser.open(self.url)
                threading.Thread(target=self._watch_background, daemon=True).start()
                return
            self.start_panel()
            self._wait_and_mark_ready(open_browser=self.open_browser_on_start)

        try:
            self.icon.run(setup=setup)
        finally:
            self.quitting = True
            self.stop_panel()  # simge bir hatayla kapanırsa panel arkada sahipsiz kalmasın


def main(argv: list[str]) -> int:
    migrate_legacy_files()  # eski sürümün proje klasöründeki ayarları (panel çalışmıyorsa)
    settings = Settings()
    at_login = "--autostart" in argv  # Başlangıç klasöründen: tarayıcı açılmasın
    app = TrayApp(settings)
    app.open_browser_on_start = not at_login
    # "Bilgisayar açılınca" açıksa panel görevle çalışır (ya da birazdan başlar): kendi panelini açma, ona bağlan.
    # Simgeden kapatıldıysa bir sonraki açılışa dek görev çalışmaz: o zaman paneli bu simge açar.
    stopped = (settings.local_dir / STOPPED_FLAG).exists()
    app.attached = app.system.autostart_mode() == "boot" and not stopped
    if not app.attached and panel_answers(app.port):
        # Zaten çalışıyor (başka bir simgeyle): ikinci kopya açma; elle açıldıysa paneli göster.
        if not at_login:
            webbrowser.open(app.url)
        return 0
    if app.attached and _icon_already_shown():
        if not at_login:
            webbrowser.open(app.url)  # simge zaten var: yalnızca paneli göster
        return 0
    app.run()
    return 0


def _icon_already_shown() -> bool:
    """Bu oturumda bağlı simge zaten açık mı? (start.bat ikinci kez açılınca ikinci simge çıkmasın.)"""
    if os.name != "nt":
        return False
    import ctypes

    global _instance_mutex
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    _instance_mutex = kernel32.CreateMutexW(None, False, "Local\\KameraPaneliSimge")  # süreç bitene dek açık
    return ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS


_instance_mutex = None


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
