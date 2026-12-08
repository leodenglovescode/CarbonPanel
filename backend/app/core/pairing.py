"""
Short-lived, single-use pairing codes for native (Android) clients.

A signed-in browser asks for a code, renders it as a QR, and the phone posts
the code back to claim a long-lived bearer token. The window between those two
events is seconds, so codes live entirely in memory — there is nothing here
worth surviving a restart, and a restart invalidating in-flight codes is the
correct behaviour rather than a limitation.

Codes are single-use: claiming one consumes it immediately, so a QR left on
screen (or photographed by someone else) can't be redeemed twice. The claim
endpoint is necessarily unauthenticated — the phone has no credentials yet —
which is why the code is high-entropy, expires in minutes, and the endpoint
sits behind the same brute-force guard as login.
"""

import secrets
import time
from dataclasses import dataclass
from threading import Lock

from app.config import settings

# Crockford-ish base32: no I/L/O/U/0/1 so a code stays unambiguous if someone
# reads it off the screen and types it instead of scanning.
_ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ"
_CODE_LEN = 12


@dataclass
class PendingPairing:
    user_id: str
    jti: str
    status_id: str
    created_at: float
    issuer_expires_at: float | None
    claimed: bool = False
    device_name: str | None = None

    def issuer_expired(self) -> bool:
        return self.issuer_expires_at is not None and time.time() >= self.issuer_expires_at


_lock = Lock()
_pending: dict[str, PendingPairing] = {}
_status: dict[str, PendingPairing] = {}


def _ttl_seconds() -> float:
    return settings.pairing_code_expire_minutes * 60


def _sweep(now: float) -> None:
    ttl = _ttl_seconds()
    for table in (_pending, _status):
        for key in [key for key, record in table.items() if now - record.created_at >= ttl]:
            del table[key]


def generate(
    user_id: str, jti: str, issuer_expires_at: float | None = None,
) -> tuple[str, str, int]:
    now = time.monotonic()
    code = "".join(secrets.choice(_ALPHABET) for _ in range(_CODE_LEN))
    status_id = secrets.token_urlsafe(24)
    record = PendingPairing(user_id, jti, status_id, now, issuer_expires_at)
    with _lock:
        _sweep(now)
        _pending[code] = record
        _status[status_id] = record
    return code, status_id, int(_ttl_seconds())


def claim(code: str) -> PendingPairing | None:
    with _lock:
        _sweep(time.monotonic())
        record = _pending.pop(code, None)
        if record and record.issuer_expired():
            return None
        return record


def peek(status_id: str, user_id: str, jti: str | None) -> tuple[str, str | None]:
    with _lock:
        _sweep(time.monotonic())
        record = _status.get(status_id)
        if record is None or record.user_id != user_id or record.jti != jti:
            return "expired", None
        if record.claimed:
            return "claimed", record.device_name
        return "pending", None


def mark_claimed(record: PendingPairing, device_name: str) -> None:
    with _lock:
        record.claimed = True
        record.device_name = device_name


def reset() -> None:
    with _lock:
        _pending.clear()
        _status.clear()
