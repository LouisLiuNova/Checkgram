"""Security primitives for Checkgram's public-facing self-hosted Web panel."""

from .auth import (
    CSRF_HEADER_NAME,
    MIN_PASSWORD_LENGTH,
    SESSION_COOKIE_NAME,
    SetupTokenManager,
    TotpChallengeStore,
    build_totp_uri,
    consume_recovery_code,
    generate_csrf_token,
    generate_recovery_codes,
    generate_session_token,
    generate_totp_secret,
    hash_password,
    hash_token,
    verify_password,
    verify_totp_code,
)
from .crypto import CryptoError, SecretBox
from .middleware import SecurityHeadersMiddleware, verify_csrf_and_origin
from .ratelimit import SlidingWindowRateLimiter, extract_client_ip, parse_trusted_proxies

__all__ = [
    "CSRF_HEADER_NAME",
    "MIN_PASSWORD_LENGTH",
    "SESSION_COOKIE_NAME",
    "CryptoError",
    "SecretBox",
    "SecurityHeadersMiddleware",
    "SetupTokenManager",
    "SlidingWindowRateLimiter",
    "TotpChallengeStore",
    "build_totp_uri",
    "consume_recovery_code",
    "extract_client_ip",
    "generate_csrf_token",
    "generate_recovery_codes",
    "generate_session_token",
    "generate_totp_secret",
    "hash_password",
    "hash_token",
    "parse_trusted_proxies",
    "verify_csrf_and_origin",
    "verify_password",
    "verify_totp_code",
]
