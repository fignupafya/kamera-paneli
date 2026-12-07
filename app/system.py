"""İşletim sistemiyle ilgili ayarlar: otomatik başlatma, güvenlik duvarı, ağ adresleri, port denetimi.

Panel hiçbir zaman yönetici olarak çalışmaz. Yönetici izni gereken iki iş (bilgisayar açılınca
başlatma görevi ve güvenlik duvarı kuralı) küçük bir PowerShell betiğiyle yapılır: yalnızca o an
Windows onay penceresi (UAC) çıkar, betik işini bitirip kapanınca yönetici yetkisi de biter.

Otomatik başlatma üç türlüdür:
  off    kapalı
  logon  oturum açınca: saatin yanındaki simgeyle (Başlangıç klasöründe kısayol; yönetici gerekmez)
  boot   bilgisayar açılınca, oturum açılmasa da (Görev Zamanlayıcı; ilk kurulumda yönetici onayı)
Görev bir kez kurulduktan sonra kapatıp açmak yönetici gerektirmez: görev yerinde kalır ama
"kapalı" işaret dosyası varken hiçbir şey başlatmaz.
"""

from __future__ import annotations

import ipaddress
import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

from app.config import PROJECT_DIR, Settings

AUTOSTART_MODES = ("off", "logon", "boot")
TASK_NAME = "Kamera Paneli"
CREATE_NO_WINDOW = 0x08000000
ELEVATION_TIMEOUT = 180  # saniye: onay penceresi + işin kendisi
# Panel bu kodla kapanınca simge de kapanır: panel artık açılışta başlayan görevle çalışacak
HANDOVER_EXIT = 3


class SystemActionError(Exception):
    """Kullanıcıya gösterilecek, işletim sistemi kaynaklı hata."""


def _hidden(args: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, errors="replace",
                          creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0, **kwargs)


class SystemIntegration:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.supported = os.name == "nt"
        self.scripts = PROJECT_DIR / "scripts"
        self.off_flag = settings.local_dir / "autostart-off"
        appdata = Path(os.environ.get("APPDATA", Path.home()))
        self.shortcut = appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Kamera Paneli.lnk"

    # ------------------------------------------------------------------ durum

    @property
    def interactive(self) -> bool:
        """Oturum açılmış masaüstünde mi çalışıyoruz? (Görevle açılışta başlayan panel 0. oturumdadır.)"""
        if not self.supported:
            return False
        import ctypes

        session = ctypes.c_ulong()
        ok = ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(session))
        return bool(ok) and session.value != 0

    @property
    def can_elevate(self) -> bool:
        """Yönetici onayı istenebilir mi? (Onay penceresi yalnızca açık bir masaüstünde görünür.)"""
        return self.supported and self.interactive

    def boot_task_exists(self) -> bool:
        return self.supported and _hidden(["schtasks", "/query", "/tn", TASK_NAME]).returncode == 0

    def autostart_mode(self) -> str:
        if not self.supported:
            return "off"
        if self.boot_task_exists() and not self.off_flag.exists():
            return "boot"
        return "logon" if self.shortcut.exists() else "off"

    @staticmethod
    def lan_addresses() -> list[str]:
        """Bu bilgisayarın ev ağındaki IPv4 adresleri (telefondan açılacak adres için)."""
        found: set[str] = set()
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                found.add(info[4][0])
        except OSError:
            pass
        try:  # varsayılan ağ arabirimi (paket gönderilmez)
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                probe.connect(("192.0.2.1", 9))
                found.add(probe.getsockname()[0])
        except OSError:
            pass
        usable = [a for a in found if not (ipaddress.ip_address(a).is_loopback or ipaddress.ip_address(a).is_link_local)]
        return sorted(usable, key=lambda a: (not ipaddress.ip_address(a).is_private, a))

    @staticmethod
    def port_available(port: int, lan: bool) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind(("0.0.0.0" if lan else "127.0.0.1", port))
            except OSError:
                return False
        return True

    # ------------------------------------------------------------------ değişiklikler

    def set_autostart(self, mode: str) -> bool:
        """Seçeneği uygular. True: görev kuruldu, bu panel kapanıp yerini görevin başlattığı panele bırakmalı."""
        if mode not in AUTOSTART_MODES:
            raise SystemActionError("Bilinmeyen otomatik başlatma seçeneği.")
        if not self.supported:
            raise SystemActionError("Otomatik başlatma yalnızca Windows'ta ayarlanabilir.")
        current = self.autostart_mode()
        if mode == current:
            return False
        if mode == "boot":
            if self.boot_task_exists() and not self.interactive:
                self.off_flag.unlink(missing_ok=True)  # zaten görevle çalışıyoruz: yeniden açmak yeter
                return False
            if not self.can_elevate:
                raise SystemActionError("Bu ayar için bilgisayarda yönetici onayı gerekir; panelin çalıştığı "
                                        "bilgisayarda oturum açıkken değiştirin.")
            # Betik görevi kurup başlatır; görev bu panel kapanıp portu bırakınca yeni paneli açar. Betik bu
            # panelin alt süreci olduğundan paneli kendisi kapatmaz (kendini de kapatırdı): panel kendisi çekilir.
            domain, name = os.environ.get("USERDOMAIN", ""), os.environ.get("USERNAME", "")
            user = f"{domain}\\{name}" if domain else name
            self.run_elevated("autostart.ps1", ["-User", user])
            # Oturum açınca simge yine çıksın: kendi panelini açmaz, arkadaki panele bağlanır (app.tray)
            self._create_shortcut()
            return True
        if current == "boot":
            self.off_flag.parent.mkdir(parents=True, exist_ok=True)
            self.off_flag.write_text("Kamera Paneli: bilgisayar açılınca başlatma kapalı.\n", encoding="utf-8")
        if mode == "logon":
            self._create_shortcut()
        else:
            self.shortcut.unlink(missing_ok=True)
        return False

    def ensure_firewall(self, port: int, may_prompt: bool = True) -> str:
        """Ev ağından erişim için güvenlik duvarı kuralı: "ok" ya da "skipped" (onay istenemedi)."""
        if not self.supported:
            return "ok"
        if self.firewall_allows(port):
            return "ok"
        if not (may_prompt and self.can_elevate):
            return "skipped"
        self.run_elevated("firewall.ps1", ["-Port", str(port)])
        return "ok"

    def firewall_allows(self, port: int) -> bool:
        script = ("$r = Get-NetFirewallRule -Group 'Kamera Paneli' -ErrorAction SilentlyContinue | "
                  "Get-NetFirewallPortFilter | Where-Object { $_.LocalPort -eq $env:KP_PORT }; "
                  "if ($r) { exit 0 } else { exit 1 }")
        result = _hidden(["powershell", "-NoProfile", "-Command", script], env={**os.environ, "KP_PORT": str(port)})
        return result.returncode == 0

    def _create_shortcut(self) -> None:
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:KP_LINK); "
                  "$s.TargetPath = $env:KP_TARGET; $s.Arguments = '-m app.tray --autostart'; "
                  "$s.WorkingDirectory = $env:KP_DIR; $s.IconLocation = $env:KP_ICON; "
                  "$s.Description = 'Kamera Paneli'; $s.Save()")
        self.shortcut.parent.mkdir(parents=True, exist_ok=True)
        env = {**os.environ, "KP_LINK": str(self.shortcut), "KP_TARGET": str(pythonw), "KP_DIR": str(PROJECT_DIR),
               "KP_ICON": str(PROJECT_DIR / "web" / "favicon.ico")}
        result = _hidden(["powershell", "-NoProfile", "-Command", script], env=env)
        if result.returncode != 0 or not self.shortcut.exists():
            raise SystemActionError("Başlangıç kısayolu oluşturulamadı.")

    def run_elevated(self, script: str, args: list[str]) -> None:
        """Betiği yönetici olarak çalıştırır (Windows onay penceresi çıkar) ve bitmesini bekler.

        Yalnızca bu betik yönetici olur; bittiğinde yetki de biter. Hata mesajını betik bir dosyaya yazar.
        """
        import ctypes
        from ctypes import wintypes

        class ShellExecuteInfo(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                        ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR),
                        ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
                        ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                        ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
                        ("hIconOrMonitor", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

        result_file = Path(tempfile.gettempdir()) / f"kamera-paneli-{os.getpid()}-{script}.txt"
        result_file.unlink(missing_ok=True)
        # Onayı başka bir yönetici hesabı verse bile işler bu kullanıcının klasörleriyle yapılsın
        args = [*args, "-ResultFile", str(result_file), "-LocalAppData", os.environ.get("LOCALAPPDATA", "")]
        quoted = " ".join(a if a.startswith("-") else f'"{a}"' for a in args)  # parametre adları tırnaksız
        info = ShellExecuteInfo()
        info.cbSize = ctypes.sizeof(info)
        info.fMask = 0x00000040 | 0x00000100  # SEE_MASK_NOCLOSEPROCESS | SEE_MASK_NOASYNC
        info.lpVerb = "runas"
        info.lpFile = "powershell.exe"
        info.lpParameters = f'-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{self.scripts / script}" {quoted}'
        info.lpDirectory = str(PROJECT_DIR)
        info.nShow = 0  # SW_HIDE
        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        if not shell32.ShellExecuteExW(ctypes.byref(info)):
            if ctypes.get_last_error() == 1223:  # ERROR_CANCELLED
                raise SystemActionError("Yönetici onayı verilmedi; değişiklik yapılmadı.")
            raise SystemActionError("Yönetici onayı istenemedi.")
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        try:
            if kernel32.WaitForSingleObject(info.hProcess, ELEVATION_TIMEOUT * 1000) != 0:
                raise SystemActionError("İşlem zamanında bitmedi.")
            code = wintypes.DWORD()
            kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
        finally:
            kernel32.CloseHandle(info.hProcess)
        message = result_file.read_text(encoding="utf-8", errors="replace").strip() if result_file.is_file() else ""
        result_file.unlink(missing_ok=True)
        if code.value != 0:
            raise SystemActionError(message or f"İşlem başarısız oldu (çıkış kodu {code.value}).")
