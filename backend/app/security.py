import hashlib
import secrets
import threading
import time

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()
# Cada verificação usa 64 MB de memória: limita quantas rodam ao mesmo tempo.
_hashing = threading.Semaphore(4)


def hash_password(password: str) -> str:
    with _hashing:
        return _hasher.hash(password)


_UNKNOWN_USER_HASH = hash_password(secrets.token_urlsafe())


def check_password(password: str, password_hash: str | None) -> bool:
    """Sem usuário, gasta o mesmo tempo, para não revelar quais logins existem."""
    with _hashing:
        try:
            _hasher.verify(password_hash or _UNKNOWN_USER_HASH, password)
        except (VerificationError, InvalidHashError):
            return False
    return password_hash is not None


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class AttemptLimiter:
    """Limita tentativas de senha. Vive na memória: zera ao reiniciar o servidor."""

    def __init__(self, window_seconds: int = 900):
        self._window = window_seconds
        self._lock = threading.Lock()
        self._attempts: dict[tuple, list[float]] = {}

    def allow(self, limits: dict[tuple, int]) -> bool:
        """Conta a tentativa em cada chave, ou recusa se alguma chegou ao limite."""
        cutoff = time.monotonic() - self._window
        with self._lock:
            for key, times in list(self._attempts.items()):
                if times[-1] <= cutoff:
                    del self._attempts[key]
            recent = {
                key: [at for at in self._attempts.get(key, []) if at > cutoff] for key in limits
            }
            if any(len(recent[key]) >= limit for key, limit in limits.items()):
                return False
            for key, times in recent.items():
                self._attempts[key] = [*times, time.monotonic()]
            return True

    def clear(self, key: tuple) -> None:
        with self._lock:
            self._attempts.pop(key, None)
