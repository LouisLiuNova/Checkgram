"""Telegram account management, Web login wizard, StringSession import, and verify routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from ...auth import SessionStore
from ...errors import AuthError
from ...service.telegram_auth import AuthFlowConflictError, AuthFlowNotFoundError
from ..deps import AppState, AuthContext, get_app_state, require_admin
from ..schemas import (
    AccountAuthStartRequest,
    AccountAuthVerifyCodeRequest,
    AccountAuthVerifyPasswordRequest,
    AccountImportSessionRequest,
)

router = APIRouter(prefix="/api/v1/accounts", tags=["accounts"])


@router.get("")
def list_accounts(
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> list[dict[str, object]]:
    store = SessionStore(state.data_dir)
    state.repo.sync_existing_sessions(store)
    workflows = state.repo.list_workflows()
    refs_map: dict[str, list[str]] = {}
    for wf in workflows:
        refs_map.setdefault(wf.account_id, []).append(wf.id)
    return [
        {
            "id": acc.id,
            "display_name": acc.display_name or acc.id,
            "identity_label": acc.identity_label,
            "session_status": acc.session_status,
            "referenced_workflows": sorted(refs_map.get(acc.id, [])),
            "last_verified_at": acc.last_verified_at.isoformat() if acc.last_verified_at else None,
            "updated_at": acc.updated_at.isoformat(),
        }
        for acc in state.repo.list_accounts()
    ]


@router.post("/auth/start")
async def start_account_auth(
    payload: AccountAuthStartRequest,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, object]:
    try:
        return await state.telegram_auth.start_login(
            account_id=payload.account_id,
            phone=payload.phone,
            display_name=payload.display_name,
            overwrite=payload.overwrite,
        )
    except AuthFlowConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/auth/{flow_id}/verify-code")
async def verify_auth_code(
    flow_id: str,
    payload: AccountAuthVerifyCodeRequest,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, object]:
    try:
        return await state.telegram_auth.verify_code(flow_id, payload.code)
    except AuthFlowNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AuthFlowConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/auth/{flow_id}/verify-password")
async def verify_auth_password(
    flow_id: str,
    payload: AccountAuthVerifyPasswordRequest,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, object]:
    try:
        return await state.telegram_auth.verify_password(flow_id, payload.password)
    except AuthFlowNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AuthFlowConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete("/auth/{flow_id}")
async def cancel_account_auth(
    flow_id: str,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, bool]:
    await state.telegram_auth.cancel_flow(flow_id)
    return {"ok": True}


@router.post("/import-session", status_code=status.HTTP_201_CREATED)
async def import_session(
    payload: AccountImportSessionRequest,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, object]:
    try:
        return await state.telegram_auth.import_session(
            account_id=payload.account_id,
            string_session=payload.string_session,
            display_name=payload.display_name,
            overwrite=payload.overwrite,
        )
    except AuthFlowConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/{account_id}/verify")
async def verify_account(
    account_id: str,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, object]:
    try:
        return await state.telegram_auth.verify_account_session(account_id)
    except AuthFlowConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete("/{account_id}")
def delete_account(
    account_id: str,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, bool]:
    refs = state.repo.workflows_referencing_account(account_id)
    if refs:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "该账号仍被以下工作流引用，无法删除",
                "workflows": refs,
            },
        )
    store = SessionStore(state.data_dir)
    try:
        session_path = store.path_for(account_id)
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    existed_db = state.repo.delete_account(account_id)
    existed_file = session_path.exists()
    if existed_file:
        session_path.unlink(missing_ok=True)
    if not existed_db and not existed_file:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="账号不存在")
    return {"ok": True}
