"""Shared FastAPI dependencies and application runtime container."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status

from ..db.models import AdminUser, WebSession
from ..db.repository import DatabaseRepository
from ..security.auth import (
    SESSION_COOKIE_NAME,
    SetupTokenManager,
    TotpChallengeStore,
    hash_token,
)
from ..security.crypto import SecretBox
from ..security.middleware import verify_csrf_and_origin
from ..security.ratelimit import IPNetwork, SlidingWindowRateLimiter
from ..service.credentials import CredentialsService
from ..service.event_bus import EventBus
from ..service.scheduler_service import SchedulerService
from ..service.telegram_auth import TelegramAuthManager


@dataclass(slots=True)
class AppState:
    data_dir: Path
    static_dir: Path | None
    legacy_config_path: Path | None
    public_url: str
    trusted_proxies: tuple[IPNetwork, ...]
    repo: DatabaseRepository
    secret_box: SecretBox
    setup_tokens: SetupTokenManager
    challenge_store: TotpChallengeStore
    login_limiter: SlidingWindowRateLimiter
    auth_limiter: SlidingWindowRateLimiter
    credentials_service: CredentialsService
    event_bus: EventBus
    scheduler: SchedulerService
    telegram_auth: TelegramAuthManager


@dataclass(frozen=True, slots=True)
class AuthContext:
    user: AdminUser
    session: WebSession


def get_app_state(request: Request) -> AppState:
    state: AppState = request.app.state.checkgram
    return state


def require_admin(
    request: Request,
    state: Annotated[AppState, Depends(get_app_state)],
) -> AuthContext:
    """Require a valid revocable HttpOnly session cookie and enforce CSRF on mutations."""
    raw_token = request.cookies.get(SESSION_COOKIE_NAME, "")
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未登录或会话已失效",
        )
    session = state.repo.get_active_session_by_token_hash(hash_token(raw_token))
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="会话已过期或已被吊销",
        )
    user = state.repo.get_admin_by_id(session.user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="管理员账户不存在",
        )
    verify_csrf_and_origin(request, session.csrf_token, public_url=state.public_url)
    state.repo.touch_session(session.id)
    return AuthContext(user=user, session=session)


def serialize_run(run: object) -> dict[str, object]:
    from ..db.models import WorkflowRun

    assert isinstance(run, WorkflowRun)
    return {
        "id": run.id,
        "workflow_id": run.workflow_id,
        "workflow_name": run.workflow_name_snapshot or run.workflow_id,
        "account_id": run.account_id,
        "trigger_type": run.trigger_type,
        "status": run.status,
        "reason": run.reason,
        "failed_step_id": run.failed_step_id,
        "attempts": run.attempts,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "duration_ms": run.duration_ms,
        "created_at": run.created_at.isoformat(),
    }
