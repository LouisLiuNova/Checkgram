from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pyotp
import pytest
from starlette.requests import Request

from checkgram.logging import redact_text
from checkgram.security import (
    CryptoError,
    SecretBox,
    SetupTokenManager,
    SlidingWindowRateLimiter,
    TotpChallengeStore,
    build_totp_uri,
    consume_recovery_code,
    extract_client_ip,
    generate_recovery_codes,
    generate_session_token,
    generate_totp_secret,
    hash_password,
    hash_token,
    parse_trusted_proxies,
    verify_password,
    verify_totp_code,
)


def test_secret_box_persists_master_key_with_0600_mode(tmp_path: Path) -> None:
    box1 = SecretBox.from_env_or_data_dir(tmp_path, environment={})
    key_file = tmp_path / ".master.key"
    assert key_file.exists()
    assert (key_file.stat().st_mode & 0o777) == 0o600

    ciphertext = box1.encrypt("super-secret-api-hash")
    assert "super-secret-api-hash" not in ciphertext

    box2 = SecretBox.from_env_or_data_dir(tmp_path, environment={})
    assert box2.decrypt(ciphertext) == "super-secret-api-hash"

    other = SecretBox.from_env_or_data_dir(tmp_path, environment={"CHECKGRAM_SECRET_KEY": "other"})
    with pytest.raises(CryptoError):
        other.decrypt(ciphertext)


def test_password_hashing_and_session_tokens() -> None:
    hashed = hash_password("correct-horse-battery")
    assert verify_password("correct-horse-battery", hashed)
    assert not verify_password("wrong-password", hashed)
    assert not verify_password("q", hashed)
    assert redact_text("quartz correct-horse-battery wrong-password") == (
        "quartz correct-horse-battery wrong-password"
    )

    with pytest.raises(ValueError):
        hash_password("short")

    raw, digest = generate_session_token()
    assert digest == hash_token(raw)
    assert raw != digest


def test_totp_and_one_time_recovery_codes() -> None:
    secret = generate_totp_secret()
    uri = build_totp_uri(secret, "admin")
    assert uri.startswith("otpauth://totp/")
    current_code = pyotp.TOTP(secret).now()
    assert verify_totp_code(secret, current_code)
    assert not verify_totp_code(secret, "000000" if current_code != "000000" else "111111")

    plain, hashed = generate_recovery_codes(4)
    ok, remaining = consume_recovery_code(plain[0], hashed)
    assert ok
    assert len(remaining) == 3
    ok_again, _ = consume_recovery_code(plain[0], remaining)
    assert not ok_again


def test_setup_token_and_challenge_store() -> None:
    manager = SetupTokenManager()
    assert manager.source == "generated"
    banner = manager.token_for_banner
    assert banner is not None
    assert manager.verify(banner)
    assert not manager.verify("wrong")
    manager.clear()
    assert not manager.is_active
    assert not manager.verify(banner)

    store = TotpChallengeStore(ttl_seconds=60)
    token = store.issue(7)
    assert store.peek_user_id(token) == 7
    assert store.consume(token) == 7
    assert store.consume(token) is None


def test_sliding_window_rate_limiter() -> None:
    now = 100.0
    limiter = SlidingWindowRateLimiter(
        max_attempts=2, window_seconds=10.0, clock=lambda: now, max_keys=2
    )
    assert limiter.check("ghost") == (True, 0)
    assert len(limiter._buckets) == 0

    assert limiter.hit("ip1") == (True, 0)
    now = 102.0
    assert limiter.hit("ip1") == (True, 0)
    allowed, retry_after = limiter.hit("ip1")
    assert not allowed
    assert retry_after >= 1

    # Partially expired window is allowed; fully expired bucket is purged on check
    now = 111.0
    assert limiter.check("ip1") == (True, 0)
    now = 113.0
    assert limiter.check("ip1") == (True, 0)
    assert "ip1" not in limiter._buckets
    assert limiter.hit("ip1") == (True, 0)

    # Cap memory when unique keys exceed max_keys
    now = 114.0
    assert limiter.hit("ip2") == (True, 0)
    now = 115.0
    assert limiter.hit("ip3") == (True, 0)
    assert len(limiter._buckets) <= 2
    assert "ip3" in limiter._buckets


def test_extract_client_ip_uses_rightmost_untrusted_hop() -> None:
    trusted = parse_trusted_proxies(None, behind_proxy=True)

    def _req(direct: str, xff: str = "") -> Request:
        headers = {"x-forwarded-for": xff} if xff else {}
        return cast(Request, SimpleNamespace(client=SimpleNamespace(host=direct), headers=headers))

    # Untrusted direct client cannot spoof X-Forwarded-For
    assert extract_client_ip(_req("203.0.113.10", "1.2.3.4"), trusted) == "203.0.113.10"
    # Appending reverse proxy: rightmost untrusted hop is the real client
    assert extract_client_ip(_req("172.18.0.5", "1.2.3.4, 198.51.100.7"), trusted) == "198.51.100.7"
    # Multiple trusted internal proxies are skipped from right to left
    assert (
        extract_client_ip(_req("172.18.0.5", "1.2.3.4, 198.51.100.7, 10.0.0.2"), trusted)
        == "198.51.100.7"
    )
    # Fallback to first hop if every listed address is trusted
    assert extract_client_ip(_req("172.18.0.5", "10.0.0.1, 10.0.0.2"), trusted) == "10.0.0.1"
