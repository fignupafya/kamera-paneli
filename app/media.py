"""Kayıt dosyalarını tarayıcıların sorunsuz oynatacağı hale getiren ffmpeg işlemleri.

Kameralar (ör. Tapo) kayıtlara standart dışı bilgi paketleri (SEI) gömer. Bazı tarayıcılar, özellikle
donanım hızlandırmalı çözücü kullananlar, bu paketler yüzünden ilk kareden sonra donar.
  * web_ready : SEI paketlerini atar, dosyayı hızlı başlayacak şekilde düzenler. Yeniden kodlama yok,
                kalite aynı, saniyeden kısa sürer. Her kayıt buradan geçer.
  * compatible: her tarayıcıda çalışan standart 720p H.264'e çevirir. Oynatıcı donma fark ederse kullanılır.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from app.domain import DeviceError

# ffmpeg takılırsa iş parçacığı sonsuza dek beklemesin. Kopyalama saniyeler sürer; 720p'ye çevirmek
# en uzun kayıtta (3 saat) yavaş bir bilgisayarda bile bir saati geçmemeli.
WEB_READY_TIMEOUT = 600
COMPATIBLE_TIMEOUT = 3600


def _ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if not path:
        raise DeviceError("Kayıt izlemek için ffmpeg gerekli. Paneli start.bat ile açın (kendisi kurar).")
    return path


def _run(args: list[str], destination: Path, timeout: float) -> None:
    tmp = destination.with_suffix(".tmp.mp4")
    # stderr dosyaya değil belleğe alınır; süre aşılırsa ffmpeg sonlandırılır (subprocess.run öldürür)
    try:
        result = subprocess.run([_ffmpeg(), "-hide_banner", "-v", "error", "-y", *args, str(tmp)],
                                capture_output=True, text=True, errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        tmp.unlink(missing_ok=True)
        raise DeviceError("Kayıt dönüştürülemedi: İşlem zamanında bitmedi.") from None
    if result.returncode != 0 or not tmp.is_file():
        tmp.unlink(missing_ok=True)
        detail = (result.stderr or "").strip().splitlines()[-1:] or ["bilinmeyen hata"]
        raise DeviceError(f"Kayıt dönüştürülemedi: {detail[0]}")
    tmp.replace(destination)


def web_ready(source: Path, destination: Path) -> None:
    _run(["-i", str(source), "-map", "0", "-c", "copy",
          "-bsf:v", "filter_units=remove_types=6",  # 6 = SEI
          "-movflags", "+faststart"], destination, WEB_READY_TIMEOUT)


def compatible(source: Path, destination: Path) -> None:
    _run(["-i", str(source), "-map", "0:v:0", "-map", "0:a?",
          "-vf", "scale=-2:720,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
          "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart"], destination, COMPATIBLE_TIMEOUT)
