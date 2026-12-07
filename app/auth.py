"""İsteğe bağlı panel şifresi.

`.env` dosyasında `PANEL_PASSWORD_HASH` tanımlıysa panel şifre ister; tanımlı değilse herkese açıktır
(varsayılan olarak yalnızca bu bilgisayardan erişilebildiği için).

  * Şifre düz metin saklanmaz: PBKDF2-SHA256 özeti (Ayarlar ekranı ya da `python -m app.auth` üretir).
  * Oturum: imzalı, HttpOnly, SameSite=Strict çerez. İmzaya şifre özeti de katılır; şifre değişince
    bütün açık oturumlar geçersiz olur.
  * Kaba kuvvet koruması: bir adresten art arda yanlış denemede bekleme süresi katlanarak artar.
"""

from __future__ import annotations

import base64
import getpass
import hashlib
import hmac
import secrets
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

COOKIE_NAME = "kamera_paneli_oturum"
# Giriş, çıkış yapılana dek sürer. Tarayıcılar çerezi en çok 400 gün saklar; panel kullanıldıkça çerez
# yenilenir (REFRESH_AFTER), böylece kullanılan bir cihazda oturum hiç düşmez. Şifre değişince hepsi kapanır.
SESSION_SECONDS = 400 * 24 * 3600
REFRESH_AFTER = 24 * 3600  # belirteç bundan eskiyse bir sonraki istekte yenisi verilir
_ITERATIONS = 600_000


# ---------------------------------------------------------------- şifre özeti

def hash_password(password: str, iterations: int = _ITERATIONS) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"pbkdf2_sha256${iterations}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt, expected = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), _unb64(salt), int(iterations))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest, _unb64(expected))


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


# ---------------------------------------------------------------- oturumlar

class Sessions:
    """İmzalı oturum belirteçleri. Sunucuda oturum listesi tutulmaz; belirteç kendini doğrular."""

    def __init__(self, password_hash: str, secret_file: Path):
        self._password_hash = password_hash
        self._secret = _load_or_create_secret(secret_file)

    def issue(self) -> tuple[str, int]:
        """(belirteç, çerez ömrü saniye)."""
        expires = int(time.time()) + SESSION_SECONDS
        return f"{expires}.{self._sign(expires)}", SESSION_SECONDS

    @staticmethod
    def needs_refresh(token: str) -> bool:
        """Geçerli bir belirteç REFRESH_AFTER'dan eskiyse True (çerez yenilensin)."""
        expires = token.split(".", 1)[0]
        return expires.isdigit() and int(expires) - time.time() < SESSION_SECONDS - REFRESH_AFTER

    def valid(self, token: str | None) -> bool:
        if not token or "." not in token:
            return False
        expires, signature = token.split(".", 1)
        if not expires.isdigit() or int(expires) < time.time():
            return False
        return hmac.compare_digest(signature, self._sign(int(expires)))

    def _sign(self, expires: int) -> str:
        message = f"{expires}|{self._password_hash}".encode()
        return _b64(hmac.new(self._secret, message, hashlib.sha256).digest())


def _load_or_create_secret(path: Path) -> bytes:
    if path.is_file():
        return bytes.fromhex(path.read_text(encoding="ascii").strip())
    path.parent.mkdir(parents=True, exist_ok=True)
    secret = secrets.token_bytes(32)
    path.write_text(secret.hex(), encoding="ascii")
    return secret


# ---------------------------------------------------------------- deneme sınırı

@dataclass
class _Failures:
    count: int = 0
    blocked_until: float = 0.0
    last_failure: float = 0.0


@dataclass
class LoginLimiter:
    """Bir adresten art arda `free` yanlış denemeden sonra bekletir: 30 sn, 1 dk, 2 dk ... en çok 15 dk.

    Son yanlış denemenin üzerinden `forget_after` geçmişse (ve bekleme bitmişse) sayaç sıfırlanır;
    aylara yayılmış birkaç yanlış deneme kilitlemesin, unutulan adresler de bellekte birikmesin.
    """

    free: int = 5
    base_delay: float = 30.0
    max_delay: float = 15 * 60
    forget_after: float = 60 * 60
    _by_address: dict[str, _Failures] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def wait_seconds(self, address: str) -> int:
        with self._lock:
            now = time.time()
            entry = self._by_address.get(address)
            if entry and self._expired(entry, now):
                del self._by_address[address]
                return 0
            return max(0, int(entry.blocked_until - now + 0.999)) if entry else 0

    def failed(self, address: str) -> None:
        with self._lock:
            now = time.time()
            for key in [k for k, e in self._by_address.items() if self._expired(e, now)]:
                del self._by_address[key]
            entry = self._by_address.setdefault(address, _Failures())
            entry.count += 1
            entry.last_failure = now
            if entry.count >= self.free:
                delay = min(self.max_delay, self.base_delay * 2 ** (entry.count - self.free))
                entry.blocked_until = now + delay

    def succeeded(self, address: str) -> None:
        with self._lock:
            self._by_address.pop(address, None)

    def _expired(self, entry: _Failures, now: float) -> bool:
        return now >= entry.blocked_until and now - entry.last_failure > self.forget_after


# ---------------------------------------------------------------- şifre belirleme aracı

def _set_env_value(env_file: Path, key: str, value: str | None) -> None:
    lines = env_file.read_text(encoding="utf-8").splitlines() if env_file.is_file() else []
    lines = [line for line in lines if not line.strip().startswith(f"{key}=")]
    if value is not None:
        lines.append(f"{key}='{value}'")  # tek tırnak: değerdeki $ işaretleri değişken sanılmasın
    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str]) -> int:
    from app.config import PROJECT_DIR, Settings
    from app.i18n import system_language, translate

    language = system_language(Settings().language)
    say = lambda text: translate(text, language)  # noqa: E731
    env_file = PROJECT_DIR / ".env"
    if "--kapat" in argv or "--off" in argv:
        _set_env_value(env_file, "PANEL_PASSWORD_HASH", None)
        print(say("Panel şifresi kaldırıldı. Panel artık şifresiz açılır (yeniden başlatınca)."))
        return 0
    print(say("Panel için yeni şifre belirleyin (en az 8 karakter). Yazarken ekranda görünmez."))
    password = getpass.getpass(say("Şifre: "))
    if len(password) < 8:
        print(say("Şifre en az 8 karakter olmalı."))
        return 1
    if getpass.getpass(say("Şifre (tekrar): ")) != password:
        print(say("Şifreler aynı değil."))
        return 1
    _set_env_value(env_file, "PANEL_PASSWORD_HASH", hash_password(password))
    print(say(f"Şifre kaydedildi ({env_file}). Değişikliğin geçmesi için paneli yeniden başlatın; "
              "açık bütün oturumlar kapanır."))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
