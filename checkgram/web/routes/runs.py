"""Execution history query, event detail, and queued run cancellation endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ...db.repository import RunListFilter
from ..deps import AppState, AuthContext, get_app_state, require_admin, serialize_run

router = APIRouter(prefix="/api/v1/runs", tags=["runs"])


@router.get("")
def list_runs(
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
    workflow_id: str | None = Query(default=None),
    account_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    trigger_type: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=200),
) -> dict[str, object]:
    start_at: datetime | None = None
    end_at: datetime | None = None
    try:
        if date_from:
            start_at = datetime.fromisoformat(date_from)
        if date_to:
            end_at = datetime.fromisoformat(date_to)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="时间筛选参数格式无效",
        ) from exc

    rows, total = state.repo.list_runs(
        RunListFilter(
            workflow_id=workflow_id,
            account_id=account_id,
            status=status_filter,
            trigger_type=trigger_type,
            start_at=start_at,
            end_at=end_at,
            offset=offset,
            limit=limit,
        )
    )
    return {
        "total": total,
        "offset": offset,
        "limit": limit,
        "items": [serialize_run(item) for item in rows],
    }


@router.get("/{run_id}")
def get_run_detail(
    run_id: str,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, object]:
    result = state.repo.get_run_with_events(run_id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="执行记录不存在")
    run, events = result
    payload = serialize_run(run)
    payload["events"] = [
        {
            "id": evt.id,
            "attempt_number": evt.attempt_number,
            "attempt_id": evt.attempt_id,
            "step_id": evt.step_id,
            "action": evt.action,
            "result": evt.result,
            "event_kind": evt.event_kind,
            "level": evt.level,
            "message": evt.message,
            "created_at": evt.created_at.isoformat(),
        }
        for evt in events
    ]
    return payload


@router.post("/{run_id}/cancel")
def cancel_run(
    run_id: str,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, object]:
    cancelled = state.scheduler.cancel_queued_run(run_id)
    if not cancelled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="仅可取消仍处于排队状态的手动任务",
        )
    return {"id": run_id, "status": "cancelled"}
