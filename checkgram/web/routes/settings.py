"""Global runtime settings and Telegram API credential management routes."""

from __future__ import annotations

from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, status

from ...errors import AuthError
from ..deps import AppState, AuthContext, get_app_state, require_admin
from ..schemas import (
    AppSettingsUpdateRequest,
    TelegramApiTestRequest,
    TelegramApiUpdateRequest,
)

router = APIRouter(prefix="/api/v1/settings", tags=["settings"])


@router.get("")
def get_settings(
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, object]:
    settings = state.repo.get_settings()
    return {
        "timezone": settings.timezone,
        "step_timeout": settings.step_timeout,
        "run_retention_days": settings.run_retention_days,
        "run_retention_max": settings.run_retention_max,
        "updated_at": settings.updated_at.isoformat(),
    }


@router.put("")
def update_settings(
    payload: AppSettingsUpdateRequest,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, object]:
    try:
        ZoneInfo(payload.timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="必须是有效的 IANA 时区名称",
        ) from exc
    updated = state.repo.update_settings(
        timezone=payload.timezone,
        step_timeout=payload.step_timeout,
        run_retention_days=payload.run_retention_days,
        run_retention_max=payload.run_retention_max,
    )
    state.scheduler.notify_config_changed()
    return {
        "timezone": updated.timezone,
        "step_timeout": updated.step_timeout,
        "run_retention_days": updated.run_retention_days,
        "run_retention_max": updated.run_retention_max,
        "updated_at": updated.updated_at.isoformat(),
    }


@router.get("/telegram-api")
def get_telegram_api_status(
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, object]:
    info = state.credentials_service.get_status()
    return {
        "configured": info.configured,
        "source": info.source,
        "api_id": info.api_id,
        "api_hash_masked": info.api_hash_masked,
    }


@router.put("/telegram-api")
def update_telegram_api(
    payload: TelegramApiUpdateRequest,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, object]:
    try:
        info = state.credentials_service.save_credentials(payload.api_id, payload.api_hash)
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {
        "configured": info.configured,
        "source": info.source,
        "api_id": info.api_id,
        "api_hash_masked": info.api_hash_masked,
    }


@router.delete("/telegram-api")
def clear_telegram_api(
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, object]:
    info = state.credentials_service.clear_database_credentials()
    return {
        "configured": info.configured,
        "source": info.source,
        "api_id": info.api_id,
        "api_hash_masked": info.api_hash_masked,
    }


@router.post("/telegram-api/test")
async def test_telegram_api(
    payload: TelegramApiTestRequest,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, object]:
    try:
        return await state.telegram_auth.test_api_credentials(
            api_id=payload.api_id,
            api_hash=payload.api_hash,
        )
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
