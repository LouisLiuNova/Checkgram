"""Symmetric encryption for sensitive fields stored inside SQLite."""

from __future__ import annotations

import base64
import hashlib
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from ..logging import register_secrets

MASTER_KEY_FILENAME = ".master.key"


class CryptoError(RuntimeError):
    """Raised when encrypting or decrypting sensitive stored fields fails."""


def _normalize_fernet_key(raw: str) -> bytes:
    stripped = raw.strip()
    if not stripped:
        raise CryptoError("encryption key must not be empty")
    try:
        Fernet(stripped.encode("ascii"))
        return stripped.encode("ascii")
    except (ValueError, UnicodeEncodeError):
        # Derive a deterministic valid Fernet key from arbitrary user-supplied passphrase.
        digest = hashlib.sha256(stripped.encode("utf-8")).digest()
        return base64.urlsafe_b64encode(digest)


def _load_or_create_key_file(data_dir: Path) -> bytes:
    data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.chmod(data_dir, 0o700)
    except OSError:
        pass
    key_path = data_dir / MASTER_KEY_FILENAME
    try:
        existing = key_path.read_text(encoding="utf-8").strip()
        if existing:
            return _normalize_fernet_key(existing)
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise CryptoError(f"cannot read master key file: {key_path.name}") from exc

    generated = Fernet.generate_key()
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=data_dir,
            prefix=".master.",
            suffix=".tmp",
            delete=False,
        ) as temp_file:
            temp_path = Path(temp_file.name)
            os.fchmod(temp_file.fileno(), 0o600)
            temp_file.write(generated + b"\n")
            temp_file.flush()
            os.fsync(temp_file.fileno())
        os.replace(temp_path, key_path)
        os.chmod(key_path, 0o600)
    except OSError as exc:
        raise CryptoError(f"cannot create master key file: {key_path.name}") from exc
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
    return generated


class SecretBox:
    """Fernet helper keyed by CHECKGRAM_SECRET_KEY or /data/.master.key."""

    def __init__(self, key: bytes) -> None:
        self._fernet = Fernet(key)
        register_secrets((key.decode("ascii"),))

    @classmethod
    def from_env_or_data_dir(
        cls,
        data_dir: Path,
        environment: Mapping[str, str] | None = None,
    ) -> SecretBox:
        env = os.environ if environment is None else environment
        raw_env_key = env.get("CHECKGRAM_SECRET_KEY", "").strip()
        if raw_env_key:
            register_secrets((raw_env_key,))
            return cls(_normalize_fernet_key(raw_env_key))
        return cls(_load_or_create_key_file(data_dir))

    def encrypt(self, plaintext: str) -> str:
        if not plaintext:
            raise CryptoError("refusing to encrypt empty secret")
        register_secrets((plaintext,))
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        try:
            plaintext = self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except (InvalidToken, UnicodeError, ValueError) as exc:
            raise CryptoError("failed to decrypt stored secret") from exc
        register_secrets((plaintext,))
        return plaintext
