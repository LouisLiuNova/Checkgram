"""Password hashing, session tokens, TOTP 2FA, and first-run setup token helpers."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from time import monotonic

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from ..logging import register_secrets

SESSION_COOKIE_NAME = "checkgram_session"
CSRF_HEADER_NAME = "X-CSRF-Token"
MIN_PASSWORD_LENGTH = 8

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash an administrator password with Argon2id."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"password must be at least {MIN_PASSWORD_LENGTH} characters long")
    register_secrets((password,))
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against an Argon2id hash without raising on mismatch."""
    register_secrets((password,))
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def hash_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest for storing session/recovery tokens."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_session_token() -> tuple[str, str]:
    """Return a high-entropy (raw_token, sha256_hash) pair."""
    raw = secrets.token_urlsafe(32)
    register_secrets((raw,))
    return raw, hash_token(raw)


def generate_csrf_token() -> str:
    """Return a random per-session CSRF token."""
    return secrets.token_urlsafe(24)


def generate_totp_secret() -> str:
    """Generate a base32 TOTP secret registered for log redaction."""
    secret = pyotp.random_base32()
    register_secrets((secret,))
    return secret


def build_totp_uri(secret: str, username: str, *, issuer: str = "Checkgram") -> str:
    """Build an otpauth:// provisioning URI for authenticator apps."""
    return pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name=issuer)


def verify_totp_code(secret: str, code: str) -> bool:
    """Verify a 6-digit TOTP code allowing 1 step clock drift."""
    normalized = "".join(ch for ch in code if ch.isdigit())
    if len(normalized) != 6:
        return False
    return bool(pyotp.TOTP(secret).verify(normalized, valid_window=1))


def generate_recovery_codes(count: int = 8) -> tuple[list[str], list[str]]:
    """Generate one-time recovery codes and their SHA-256 hashes."""
    plain_codes: list[str] = []
    hashed_codes: list[str] = []
    for _ in range(count):
        raw = secrets.token_hex(4).upper()
        formatted = f"{raw[:4]}-{raw[4:]}"
        plain_codes.append(formatted)
        hashed_codes.append(hash_token(formatted))
    register_secrets(plain_codes)
    return plain_codes, hashed_codes


def consume_recovery_code(code: str, hashed_codes: Sequence[str]) -> tuple[bool, list[str]]:
    """Consume a matching one-time recovery code and return remaining hashes."""
    normalized = code.strip().upper().replace(" ", "")
    if len(normalized) == 8 and "-" not in normalized:
        normalized = f"{normalized[:4]}-{normalized[4:]}"
    digest = hash_token(normalized)
    remaining: list[str] = []
    matched = False
    for stored in hashed_codes:
        if not matched and hmac.compare_digest(stored, digest):
            matched = True
            continue
        remaining.append(stored)
    return matched, remaining


class SetupTokenManager:
    """Guards initial public-facing /setup against unauthorized takeover."""

    def __init__(self, *, configured_token: str | None = None) -> None:
        token = (configured_token or "").strip()
        if token:
            self._token: str | None = token
            self._source = "env"
        else:
            self._token = secrets.token_urlsafe(18)
            self._source = "generated"

    @property
    def source(self) -> str:
        return self._source

    @property
    def token_for_banner(self) -> str | None:
        """Return generated token only for the one-time startup operator banner."""
        return self._token if self._source == "generated" else None

    @property
    def is_active(self) -> bool:
        return self._token is not None

    def verify(self, candidate: str) -> bool:
        if self._token is None:
            return False
        return hmac.compare_digest(self._token, candidate.strip())

    def clear(self) -> None:
        self._token = None


@dataclass(slots=True)
class TotpChallenge:
    user_id: int
    expires_at: float


class TotpChallengeStore:
    """Short-lived in-memory challenge tokens bridging password check and TOTP step."""

    def __init__(self, *, ttl_seconds: float = 300.0) -> None:
        self.ttl_seconds = ttl_seconds
        self._items: dict[str, TotpChallenge] = {}

    def issue(self, user_id: int) -> str:
        self._purge()
        token = secrets.token_urlsafe(24)
        self._items[token] = TotpChallenge(
            user_id=user_id, expires_at=monotonic() + self.ttl_seconds
        )
        return token

    def consume(self, token: str) -> int | None:
        self._purge()
        item = self._items.pop(token, None)
        if item is None:
            return None
        if monotonic() > item.expires_at:
            return None
        return item.user_id

    def peek_user_id(self, token: str) -> int | None:
        self._purge()
        item = self._items.get(token)
        if item is None or monotonic() > item.expires_at:
            return None
        return item.user_id

    def _purge(self) -> None:
        now = monotonic()
        expired = [key for key, value in self._items.items() if now > value.expires_at]
        for key in expired:
            self._items.pop(key, None)
