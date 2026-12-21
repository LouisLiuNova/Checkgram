"""Unified resolution of Telegram API credentials from encrypted DB or environment."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from ..auth import ApiCredentials, load_api_credentials
from ..db.repository import DatabaseRepository
from ..errors import AuthError
from ..logging import register_secrets
from ..security.crypto import CryptoError, SecretBox

CredentialSource = Literal["database", "env", "none"]


@dataclass(frozen=True, slots=True)
class ApiCredentialsStatus:
    configured: bool
    source: CredentialSource
    api_id: int | None
    api_hash_masked: str | None


def mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 4:
        return "*" * len(value)
    return f"{'*' * min(8, len(value) - 4)}{value[-4:]}"


class CredentialsService:
    """Resolve Telegram API credentials with DB override over environment fallback."""

    def __init__(
        self,
        repo: DatabaseRepository,
        secret_box: SecretBox,
        *,
        environment: Mapping[str, str] | None = None,
    ) -> None:
        self.repo = repo
        self.secret_box = secret_box
        self._environment = environment

    def get_credentials(self) -> ApiCredentials:
        """Return active Telegram API credentials or raise AuthError if missing."""
        settings = self.repo.get_settings()
        if settings.telegram_api_id is not None and settings.telegram_api_hash_enc:
            try:
                api_hash = self.secret_box.decrypt(settings.telegram_api_hash_enc)
            except CryptoError as exc:
                raise AuthError("数据库中保存的 Telegram API Hash 无法解密") from exc
            register_secrets((api_hash,))
            return ApiCredentials(api_id=settings.telegram_api_id, api_hash=api_hash)

        env = os.environ if self._environment is None else self._environment
        creds = load_api_credentials(env)
        register_secrets((creds.api_hash,))
        return creds

    def get_status(self) -> ApiCredentialsStatus:
        """Return non-sensitive metadata for the Web settings screen."""
        settings = self.repo.get_settings()
        if settings.telegram_api_id is not None and settings.telegram_api_hash_enc:
            try:
                api_hash = self.secret_box.decrypt(settings.telegram_api_hash_enc)
                masked = mask_secret(api_hash)
            except CryptoError:
                masked = "[decrypt-error]"
            return ApiCredentialsStatus(
                configured=True,
                source="database",
                api_id=settings.telegram_api_id,
                api_hash_masked=masked,
            )

        env = os.environ if self._environment is None else self._environment
        try:
            creds = load_api_credentials(env)
            register_secrets((creds.api_hash,))
        except AuthError:
            return ApiCredentialsStatus(
                configured=False,
                source="none",
                api_id=None,
                api_hash_masked=None,
            )
        return ApiCredentialsStatus(
            configured=True,
            source="env",
            api_id=creds.api_id,
            api_hash_masked=mask_secret(creds.api_hash),
        )

    def save_credentials(self, api_id: int, api_hash: str) -> ApiCredentialsStatus:
        if api_id <= 0:
            raise AuthError("TELEGRAM_API_ID 必须是正整数")
        cleaned_hash = api_hash.strip()
        if not cleaned_hash:
            raise AuthError("TELEGRAM_API_HASH 不能为空")
        register_secrets((cleaned_hash,))
        encrypted = self.secret_box.encrypt(cleaned_hash)
        self.repo.set_telegram_api_credentials(api_id, encrypted)
        return self.get_status()

    def clear_database_credentials(self) -> ApiCredentialsStatus:
        self.repo.clear_telegram_api_credentials()
        return self.get_status()
