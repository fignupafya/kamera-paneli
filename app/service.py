"""İş kuralları: kamera ekleme/düzenleme/silme, şifrelerin korunması, yayınların güncellenmesi,
kameraların ek yeteneklerine (kontroller, kayıtlar) erişim.

Web katmanı yalnızca bu sınıfı çağırır; dosyaya, go2rtc'ye ya da markalara doğrudan dokunmaz.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from typing import Any

from app.adapters import get_adapter
from app.capabilities import ControlPanel, RecordingSource
from app.domain import Camera, CheckResult, UnsupportedError, ValidationError, slugify
from app.repository import CameraRepository
from app.streaming import StreamServer

SECRET_MASK = "********"

# Biri izlerken bilgiler en fazla bu kadar saniyede bir kameraya sorulur (izleyen yoksa hiç sorulmaz).
VERIFY_MAX_AGE = 60
# Yayın koptuktan sonraki yeniden bağlanmada zorunlu denetim, bundan sık yapılmaz.
VERIFY_MIN_GAP = 10


class CameraService:
    def __init__(self, repository: CameraRepository, streams: StreamServer):
        self._repo = repository
        self._streams = streams
        # Kamera id -> doğrulama sorunu (ör. şifre artık geçersiz). Bu kameraların yayını go2rtc'ye verilmez,
        # böylece yanlış bilgiyle sürekli bağlanılmaya çalışılıp kamera kilitlenmez.
        self._problems: dict[str, str] = {}
        self._applied: dict[str, str] | None = None
        self._verified_at: dict[str, float] = {}  # kamera id -> son başarılı doğrulama (monotonic)
        self._stale: set[str] = set()  # yayını koptu: bir sonraki bağlantıdan önce yeniden doğrulanır
        self._verify_locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)
        self._apply_lock = threading.Lock()

    # ----- okuma

    def list(self) -> list[Camera]:
        return sorted(self._repo.list(), key=lambda c: c.name.casefold())

    def get(self, camera_id: str) -> Camera:
        return self._repo.get(camera_id)

    def public_view(self, camera: Camera) -> dict[str, Any]:
        """Tarayıcıya gönderilecek hali: şifreler maskeli, yayın adları ve yetenekler hazır."""
        adapter = get_adapter(camera.kind)
        settings = {k: (SECRET_MASK if k in adapter.secret_keys and v else v) for k, v in camera.settings.items()}
        problem = self._problems.get(camera.id)
        qualities = {} if problem else adapter.stream_sources(camera.settings)
        return {
            "id": camera.id,
            "name": camera.name,
            "kind": camera.kind,
            "settings": settings,
            "streams": {q.value: camera.stream_name(q) for q in qualities},
            "problem": problem,
            "features": {  # sorunlu kamerada kapalı: arayüz kameraya istek göndermesin
                "controls": not problem and adapter.controls(camera.settings) is not None,
                "recordings": not problem and adapter.recordings(camera.settings) is not None,
                "talk": not problem and adapter.supports_talk(camera.settings),
            },
        }

    # ----- yazma

    def create(self, name: str, kind: str, settings: dict[str, Any]) -> Camera:
        name = _clean_name(name)
        camera = Camera(id=self._unique_id(name), name=name, kind=kind, settings=_validated(kind, settings))
        self._repo.save(camera)
        self._mark_verified(camera.id)
        self.sync_streams()
        return camera

    def update(self, camera_id: str, name: str, kind: str, settings: dict[str, Any]) -> Camera:
        current = self._repo.get(camera_id)
        settings = self._with_saved_secrets(current, kind, settings)
        camera = Camera(id=current.id, name=_clean_name(name), kind=kind, settings=_validated(kind, settings))
        self._repo.save(camera)
        self._mark_verified(camera.id)
        self.sync_streams()
        return camera

    def delete(self, camera_id: str) -> None:
        self._repo.delete(camera_id)
        self._problems.pop(camera_id, None)
        self._verified_at.pop(camera_id, None)
        self._stale.discard(camera_id)
        self.sync_streams()

    # ----- bağlantı testi

    def check(self, camera_id: str) -> CheckResult:
        camera = self._repo.get(camera_id)
        return get_adapter(camera.kind).check(camera.settings)

    def check_draft(self, kind: str, settings: dict[str, Any], camera_id: str | None = None) -> CheckResult:
        """Formdaki bilgileri kaydetmeden dener. Düzenlemede boş bırakılan şifreler kayıtlı olanlardan alınır."""
        if camera_id:
            settings = self._with_saved_secrets(self._repo.get(camera_id), kind, settings)
        adapter = get_adapter(kind)
        return adapter.check(adapter.validate(settings))

    # ----- ek yetenekler

    def controls(self, camera_id: str) -> ControlPanel:
        camera = self._repo.get(camera_id)
        panel = get_adapter(camera.kind).controls(camera.settings)
        if panel is None:
            raise UnsupportedError("Bu kameranın ayar paneli yok (Tapo kameralarda TP-Link şifresi gerekir).")
        return panel

    def recordings(self, camera_id: str) -> RecordingSource:
        camera = self._repo.get(camera_id)
        source = get_adapter(camera.kind).recordings(camera.settings)
        if source is None:
            raise UnsupportedError("Bu kameranın kendi kayıtlarına erişilemiyor (Tapo kameralarda TP-Link şifresi gerekir).")
        return source

    # ----- yayınlar

    def stream_table(self) -> dict[str, str]:
        table: dict[str, str] = {}
        for camera in self._repo.list():
            if camera.id in self._problems:
                continue
            for quality, source in get_adapter(camera.kind).stream_sources(camera.settings).items():
                table[camera.stream_name(quality)] = source
        return table

    def camera_for_stream(self, stream_name: str) -> Camera | None:
        """Yayın adının ait olduğu kamera (yayını durdurulmuş olsa da)."""
        for camera in self._repo.list():
            qualities = get_adapter(camera.kind).stream_sources(camera.settings)
            if any(camera.stream_name(q) == stream_name for q in qualities):
                return camera
        return None

    def ensure_valid(self, camera_id: str, max_age: float = VERIFY_MAX_AGE) -> str | None:
        """Kayıtlı bilgilerin hâlâ geçerli olduğunu gerekirse kameraya sorar; sorun varsa onu döndürür.

        Kameraya yalnızca biri izlerken gidilir (bağlanmadan hemen önce ve izlenirken belirli aralıklarla);
        kimse bakmıyorsa hiç istek gönderilmez. Geçersiz çıkan kameranın yayını kapatılır ve bilgiler
        düzeltilip kaydedilene kadar o kameraya bir daha bağlanılmaz (yanlış şifreyle tekrar tekrar
        denemek kamerayı kilitler).
        """
        with self._verify_locks[camera_id]:  # aynı kamera için aynı anda tek denetim
            if camera_id in self._problems:
                return self._problems[camera_id]
            age = time.monotonic() - self._verified_at.get(camera_id, float("-inf"))
            if age < max_age and not (camera_id in self._stale and age >= VERIFY_MIN_GAP):
                return None
            camera = self._repo.get(camera_id)
            try:
                get_adapter(camera.kind).verify(camera.settings)
            except ValidationError as e:
                return self.stop_stream(camera_id, str(e))
            self._mark_verified(camera_id)
            return None

    def mark_stale(self, camera_id: str) -> None:
        """Yayın beklenmedik biçimde koptu (ör. şifre değişti): yeniden bağlanmadan önce doğrulansın."""
        self._stale.add(camera_id)

    def stop_stream(self, camera_id: str, problem: str) -> str:
        """Kameranın yayınını kapatır; bilgiler düzeltilip kaydedilene kadar ona bağlanılmaz."""
        self._problems[camera_id] = problem
        self._verified_at.pop(camera_id, None)
        self._stale.discard(camera_id)
        self.sync_streams()
        return problem

    def sync_streams(self) -> None:
        """go2rtc'yi kayıtlı kameralarla eşitler; yayın listesi değişmediyse yeniden başlatmaz.

        Kameralara istek göndermez: bilgiler yalnızca izlenirken denetlenir (bkz. ensure_valid).
        """
        with self._apply_lock:
            table = self.stream_table()
            if table != self._applied:
                self._streams.apply(table)
                self._applied = table

    # ----- yardımcılar

    def _mark_verified(self, camera_id: str) -> None:
        self._problems.pop(camera_id, None)
        self._stale.discard(camera_id)
        self._verified_at[camera_id] = time.monotonic()

    @staticmethod
    def _with_saved_secrets(current: Camera, kind: str, settings: dict[str, Any]) -> dict[str, Any]:
        """Boş ya da maskeli gönderilen şifre "değiştirme" demektir: kayıtlı olan kullanılır (tür aynıysa)."""
        if kind != current.kind:
            return settings
        keep = {
            k: current.settings.get(k, "")
            for k in get_adapter(kind).secret_keys
            if settings.get(k) in (None, "", SECRET_MASK)
        }
        return {**settings, **keep}

    def _unique_id(self, name: str) -> str:
        taken = {c.id for c in self._repo.list()}
        base = slugify(name)
        candidate, n = base, 2
        while candidate in taken:
            candidate, n = f"{base}-{n}", n + 1
        return candidate


def _validated(kind: str, settings: dict[str, Any]) -> dict[str, Any]:
    """Biçim denetimi + kameradan öğrenilenler + (destekleyen türlerde) doğrulama. Yanlış bilgi kaydedilmez."""
    adapter = get_adapter(kind)
    clean = adapter.discover(adapter.validate(settings))
    adapter.verify(clean)
    return clean


def _clean_name(name: str) -> str:
    name = (name or "").strip()
    if not name:
        raise ValidationError("Kamera adı boş olamaz.")
    return name
