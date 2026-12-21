"""Pydantic request and response schemas for Checkgram's REST API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class SetupInitializeRequest(BaseModel):
    setup_token: str = Field(default="")
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=8, max_length=128)
    timezone: str = Field(default="Asia/Shanghai", max_length=64)
    import_legacy_config: bool = False


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class LoginTotpRequest(BaseModel):
    challenge_token: str = Field(min_length=1)
    code: str = Field(min_length=1, max_length=32)


class WorkflowCasePayload(BaseModel):
    id: str
    match: str
    value: str
    next: str


class WorkflowStepPayload(BaseModel):
    id: str
    type: str
    text: str | None = None
    button_match: str | None = None
    timeout: int | None = None
    next: str | None = None
    timeout_next: str | None = None
    cases: list[WorkflowCasePayload] = Field(default_factory=list)


class WorkflowPayload(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    name: str = Field(default="", max_length=128)
    description: str = Field(default="", max_length=512)
    account_id: str = Field(min_length=1, max_length=64)
    target: str = Field(min_length=1, max_length=128)
    enabled: bool = True
    times: list[str]
    steps: list[dict[str, Any]]


class WorkflowToggleRequest(BaseModel):
    enabled: bool


class WorkflowTargetTestRequest(BaseModel):
    account_id: str = Field(min_length=1, max_length=64)
    target: str = Field(min_length=1, max_length=128)


class TomlImportRequest(BaseModel):
    toml_text: str = Field(min_length=1)
    mode: Literal["merge", "replace"] = "merge"
    dry_run: bool = True


class AccountAuthStartRequest(BaseModel):
    account_id: str = Field(min_length=1, max_length=64)
    display_name: str = Field(default="", max_length=128)
    phone: str = Field(min_length=1, max_length=64)
    overwrite: bool = False


class AccountAuthVerifyCodeRequest(BaseModel):
    code: str = Field(min_length=1, max_length=32)


class AccountAuthVerifyPasswordRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class AccountImportSessionRequest(BaseModel):
    account_id: str = Field(min_length=1, max_length=64)
    display_name: str = Field(default="", max_length=128)
    string_session: str = Field(min_length=1)
    overwrite: bool = False


class AppSettingsUpdateRequest(BaseModel):
    timezone: str = Field(min_length=1, max_length=64)
    step_timeout: int = Field(ge=1, le=3600)
    run_retention_days: int = Field(ge=1, le=3650)
    run_retention_max: int = Field(ge=10, le=100000)


class TelegramApiUpdateRequest(BaseModel):
    api_id: int = Field(gt=0)
    api_hash: str = Field(min_length=1, max_length=256)


class TelegramApiTestRequest(BaseModel):
    api_id: int | None = Field(default=None, gt=0)
    api_hash: str | None = Field(default=None, max_length=256)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
    revoke_other_sessions: bool = True


class TotpEnableRequest(BaseModel):
    secret: str = Field(min_length=16, max_length=64)
    code: str = Field(min_length=6, max_length=12)


class TotpDisableRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=1, max_length=32)
