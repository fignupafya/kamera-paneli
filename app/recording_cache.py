"""İzlenen kayıtların geçici kopyaları.

Kameranın hafızasındaki bir kayıt ilk izlendiğinde indirilir, tarayıcıya uygun hale getirilir
(app/media.py) ve buraya konur; tekrar izlenince yeniden indirilmez. İstenirse ayrıca her tarayıcıda
çalışan "uyumlu" (720p) kopyası üretilir. Klasör en fazla `keep` dosya tutar, eskileri silinir.
"""

from __future__ import annotations

import asyncio
import re
from collections import defaultdict
from pathlib import Path
from typing import Callable

from app import media
from app.capabilities import RecordingSource
from app.domain import Recording

ORIGINAL, COMPATIBLE = "orijinal", "uyumlu"
_FORMAT_VERSION = "v2"  # dosyaların hazırlanış biçimi değişirse eski önbellek kullanılmasın


class RecordingCache:
    def __init__(self, directory: Path, keep: int = 40,
                 web_ready: Callable[[Path, Path], None] = media.web_ready,
                 compatible: Callable[[Path, Path], None] = media.compatible):
        self._dir = directory
        self._keep = keep
        self._web_ready = web_ready
        self._compatible = compatible
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    def path_for(self, camera_id: str, recording: Recording, variant: str = ORIGINAL) -> Path:
        safe_id = re.sub(r"[^a-z0-9-]", "", camera_id)
        return self._dir / safe_id / f"{recording.start}-{recording.end}.{_FORMAT_VERSION}.{variant}.mp4"

    async def get(self, camera_id: str, recording: Recording, source: RecordingSource, variant: str = ORIGINAL) -> Path:
        original = self.path_for(camera_id, recording)
        # Kamera aynı anda tek indirmeye izin verir; aynı kamera için sıraya sokulur.
        async with self._locks[camera_id]:
            if not original.is_file():
                raw = original.with_suffix(".raw.mp4")
                try:
                    await source.fetch(recording, raw)
                    await asyncio.to_thread(self._web_ready, raw, original)
                finally:
                    raw.unlink(missing_ok=True)
            if variant == ORIGINAL:
                self._prune()
                return original
            converted = self.path_for(camera_id, recording, COMPATIBLE)
            if not converted.is_file():
                await asyncio.to_thread(self._compatible, original, converted)
            self._prune()
            return converted

    def _prune(self) -> None:
        files = sorted(self._dir.glob("*/*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[self._keep:]:
            old.unlink(missing_ok=True)
