"""SQLModel table definitions and UTC timestamp helpers."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlmodel import Field, SQLModel


def utc_now() -> datetime:
    """Return the current aware UTC datetime."""
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    """Attach UTC timezone to naive SQLite datetimes or convert aware ones to UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class SchemaMigration(SQLModel, table=True):
    """Applied database schema version record."""

    __tablename__ = "schema_migrations"

    version: int = Field(primary_key=True)
    applied_at: datetime = Field(default_factory=utc_now)


class AdminUser(SQLModel, table=True):
    """Single administrator account credentials and optional TOTP configuration."""

    __tablename__ = "admin_users"

    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(unique=True, index=True, max_length=64)
    password_hash: str
    totp_secret_enc: str | None = Field(default=None)
    totp_enabled: bool = Field(default=False)
    recovery_codes_hash_json: str = Field(default="[]")
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class WebSession(SQLModel, table=True):
    """Server-side revocable administrator session."""

    __tablename__ = "web_sessions"

    id: str = Field(primary_key=True, max_length=64)
    user_id: int = Field(foreign_key="admin_users.id", index=True)
    token_hash: str = Field(unique=True, index=True, max_length=64)
    csrf_token: str = Field(max_length=128)
    ip_hint: str = Field(default="", max_length=64)
    user_agent: str = Field(default="", max_length=256)
    created_at: datetime = Field(default_factory=utc_now)
    last_seen_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime
    revoked_at: datetime | None = Field(default=None)


class AppSettings(SQLModel, table=True):
    """Singleton global runtime settings and encrypted Telegram API credentials."""

    __tablename__ = "app_settings"

    id: int = Field(default=1, primary_key=True)
    timezone: str = Field(default="Asia/Shanghai", max_length=64)
    step_timeout: int = Field(default=30)
    telegram_api_id: int | None = Field(default=None)
    telegram_api_hash_enc: str | None = Field(default=None)
    run_retention_days: int = Field(default=90)
    run_retention_max: int = Field(default=5000)
    updated_at: datetime = Field(default_factory=utc_now)


class TelegramAccount(SQLModel, table=True):
    """Metadata for a local Telegram account alias; StringSession stays in /data/*.session."""

    __tablename__ = "telegram_accounts"

    id: str = Field(primary_key=True, max_length=64)
    display_name: str = Field(default="", max_length=128)
    identity_label: str = Field(default="", max_length=256)
    session_status: str = Field(default="missing", max_length=32)
    last_verified_at: datetime | None = Field(default=None)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class WorkflowRecord(SQLModel, table=True):
    """Persisted workflow definition validated through checkgram.config.parse_config."""

    __tablename__ = "workflows"

    id: str = Field(primary_key=True, max_length=128)
    name: str = Field(default="", max_length=128)
    description: str = Field(default="", max_length=512)
    account_id: str = Field(index=True, max_length=64)
    target: str = Field(max_length=128)
    enabled: bool = Field(default=True)
    times_json: str = Field(default="[]")
    steps_json: str = Field(default="[]")
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class WorkflowRun(SQLModel, table=True):
    """Persisted execution round summary."""

    __tablename__ = "workflow_runs"

    id: str = Field(primary_key=True, max_length=64)
    workflow_id: str = Field(index=True, max_length=128)
    workflow_name_snapshot: str = Field(default="", max_length=128)
    account_id: str = Field(index=True, max_length=64)
    trigger_type: str = Field(max_length=32)
    status: str = Field(index=True, max_length=32)
    reason: str = Field(default="", max_length=64)
    failed_step_id: str | None = Field(default=None, max_length=128)
    attempts: int = Field(default=0)
    started_at: datetime | None = Field(default=None)
    finished_at: datetime | None = Field(default=None)
    duration_ms: int | None = Field(default=None)
    created_at: datetime = Field(default_factory=utc_now, index=True)


class WorkflowRunEvent(SQLModel, table=True):
    """Redacted step-level operational event recorded during a workflow run."""

    __tablename__ = "workflow_run_events"

    id: int | None = Field(default=None, primary_key=True)
    run_id: str = Field(foreign_key="workflow_runs.id", index=True, max_length=64)
    attempt_number: int = Field(default=1)
    attempt_id: str = Field(default="", max_length=64)
    step_id: str = Field(default="-", max_length=128)
    action: str = Field(default="-", max_length=32)
    result: str = Field(default="-", max_length=64)
    event_kind: str | None = Field(default=None, max_length=32)
    level: str = Field(default="INFO", max_length=16)
    message: str = Field(default="", max_length=512)
    created_at: datetime = Field(default_factory=utc_now, index=True)
