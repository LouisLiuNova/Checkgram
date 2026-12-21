"""Workflow CRUD, validation, TOML import/export, manual trigger, and target test routes."""

from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response, status

from ...config_codec import (
    dump_config_toml,
    dump_single_workflow_toml,
    parse_toml_text,
    validate_workflow_draft,
    workflow_config_to_dict,
)
from ...db.models import WorkflowRecord
from ...errors import AuthError, ConfigError
from ..deps import AppState, AuthContext, get_app_state, require_admin, serialize_run
from ..schemas import (
    TomlImportRequest,
    WorkflowPayload,
    WorkflowTargetTestRequest,
    WorkflowToggleRequest,
)

router = APIRouter(prefix="/api/v1", tags=["workflows"])


def _serialize_workflow(
    record: WorkflowRecord,
    *,
    account_status_map: dict[str, str],
    next_run_map: dict[str, str],
    latest_runs: dict[str, Any],
    toml_preview: str | None = None,
) -> dict[str, Any]:
    times: list[str] = json.loads(record.times_json or "[]")
    steps: list[dict[str, Any]] = json.loads(record.steps_json or "[]")
    last_run = latest_runs.get(record.id)
    payload: dict[str, Any] = {
        "id": record.id,
        "name": record.name or record.id,
        "description": record.description,
        "account_id": record.account_id,
        "account_session_status": account_status_map.get(record.account_id, "missing"),
        "target": record.target,
        "enabled": record.enabled,
        "times": times,
        "steps": steps,
        "next_run_at": next_run_map.get(record.id) if record.enabled else None,
        "last_run": serialize_run(last_run) if last_run is not None else None,
        "created_at": record.created_at.isoformat(),
        "updated_at": record.updated_at.isoformat(),
    }
    if toml_preview is not None:
        payload["toml_preview"] = toml_preview
    return payload


@router.get("/workflows")
def list_workflows(
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> list[dict[str, Any]]:
    records = state.repo.list_workflows()
    account_status_map = {acc.id: acc.session_status for acc in state.repo.list_accounts()}
    next_map = state.scheduler.next_run_map()
    latest_runs = state.repo.get_latest_run_by_workflow()
    return [
        _serialize_workflow(
            rec,
            account_status_map=account_status_map,
            next_run_map=next_map,
            latest_runs=latest_runs,
        )
        for rec in records
    ]


@router.get("/workflows/{workflow_id}")
def get_workflow(
    workflow_id: str,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, Any]:
    record = state.repo.get_workflow(workflow_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="工作流不存在")
    settings = state.repo.get_settings()
    account_status_map = {acc.id: acc.session_status for acc in state.repo.list_accounts()}
    next_map = state.scheduler.next_run_map()
    latest_runs = state.repo.get_latest_run_by_workflow()
    toml_preview = ""
    try:
        wf_cfg = validate_workflow_draft(
            settings,
            {
                "id": record.id,
                "account": record.account_id,
                "target": record.target,
                "times": json.loads(record.times_json),
                "steps": json.loads(record.steps_json),
            },
        )
        toml_preview = dump_single_workflow_toml(settings, wf_cfg)
    except ConfigError:
        toml_preview = ""
    return _serialize_workflow(
        record,
        account_status_map=account_status_map,
        next_run_map=next_map,
        latest_runs=latest_runs,
        toml_preview=toml_preview,
    )


@router.post("/workflows/validate")
def validate_workflow(
    payload: WorkflowPayload,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, Any]:
    settings = state.repo.get_settings()
    try:
        parsed = validate_workflow_draft(settings, payload.model_dump())
    except ConfigError as exc:
        return {
            "valid": False,
            "errors": [{"path": exc.path, "message": exc.message}],
            "toml_preview": "",
        }
    return {
        "valid": True,
        "errors": [],
        "toml_preview": dump_single_workflow_toml(settings, parsed),
    }


@router.post("/workflows/test-target")
async def test_workflow_target(
    payload: WorkflowTargetTestRequest,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, Any]:
    try:
        return await state.telegram_auth.test_workflow_target(
            account_id=payload.account_id,
            target=payload.target,
        )
    except AuthError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post("/workflows", status_code=status.HTTP_201_CREATED)
def create_workflow(
    payload: WorkflowPayload,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, Any]:
    if state.repo.get_workflow(payload.id) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"工作流 ID {payload.id!r} 已存在",
        )
    settings = state.repo.get_settings()
    existing = state.repo.list_workflows()
    try:
        parsed = validate_workflow_draft(
            settings,
            payload.model_dump(),
            existing_workflows=existing,
        )
    except ConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"path": exc.path, "message": exc.message},
        ) from exc

    normalized = workflow_config_to_dict(parsed)
    record = state.repo.upsert_workflow(
        workflow_id=parsed.id,
        name=payload.name.strip() or parsed.id,
        description=payload.description.strip(),
        account_id=parsed.account_id,
        target=parsed.target,
        enabled=payload.enabled,
        times=normalized["times"],
        steps=normalized["steps"],
    )
    state.scheduler.notify_config_changed()
    account_status_map = {acc.id: acc.session_status for acc in state.repo.list_accounts()}
    return _serialize_workflow(
        record,
        account_status_map=account_status_map,
        next_run_map=state.scheduler.next_run_map(),
        latest_runs=state.repo.get_latest_run_by_workflow(),
        toml_preview=dump_single_workflow_toml(settings, parsed),
    )


@router.put("/workflows/{workflow_id}")
def update_workflow(
    workflow_id: str,
    payload: WorkflowPayload,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, Any]:
    if state.repo.get_workflow(workflow_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="工作流不存在")
    if payload.id != workflow_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="暂不支持直接重命名工作流 ID，请新建后删除旧记录",
        )
    settings = state.repo.get_settings()
    existing = state.repo.list_workflows()
    try:
        parsed = validate_workflow_draft(
            settings,
            payload.model_dump(),
            existing_workflows=existing,
            exclude_workflow_id=workflow_id,
        )
    except ConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"path": exc.path, "message": exc.message},
        ) from exc

    normalized = workflow_config_to_dict(parsed)
    record = state.repo.upsert_workflow(
        workflow_id=parsed.id,
        name=payload.name.strip() or parsed.id,
        description=payload.description.strip(),
        account_id=parsed.account_id,
        target=parsed.target,
        enabled=payload.enabled,
        times=normalized["times"],
        steps=normalized["steps"],
    )
    state.scheduler.notify_config_changed()
    account_status_map = {acc.id: acc.session_status for acc in state.repo.list_accounts()}
    return _serialize_workflow(
        record,
        account_status_map=account_status_map,
        next_run_map=state.scheduler.next_run_map(),
        latest_runs=state.repo.get_latest_run_by_workflow(),
        toml_preview=dump_single_workflow_toml(settings, parsed),
    )


@router.patch("/workflows/{workflow_id}/toggle")
def toggle_workflow(
    workflow_id: str,
    payload: WorkflowToggleRequest,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, Any]:
    record = state.repo.toggle_workflow(workflow_id, payload.enabled)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="工作流不存在")
    state.scheduler.notify_config_changed()
    return {
        "id": record.id,
        "enabled": record.enabled,
        "next_run_at": state.scheduler.next_run_map().get(record.id) if record.enabled else None,
    }


@router.delete("/workflows/{workflow_id}")
def delete_workflow(
    workflow_id: str,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, bool]:
    deleted = state.repo.delete_workflow(workflow_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="工作流不存在")
    state.scheduler.notify_config_changed()
    return {"ok": True}


@router.post("/workflows/{workflow_id}/run", status_code=status.HTTP_202_ACCEPTED)
def trigger_manual_run(
    workflow_id: str,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, Any]:
    try:
        return state.scheduler.enqueue_manual_run(workflow_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="工作流不存在") from exc


@router.post("/config/import-toml")
def import_toml(
    payload: TomlImportRequest,
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> dict[str, Any]:
    try:
        parsed = parse_toml_text(payload.toml_text)
    except ConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"path": exc.path, "message": exc.message},
        ) from exc

    existing_ids = {wf.id for wf in state.repo.list_workflows()}
    incoming_ids = [wf.id for wf in parsed.workflows]
    created = [wid for wid in incoming_ids if wid not in existing_ids]
    updated = [wid for wid in incoming_ids if wid in existing_ids]
    removed = sorted(existing_ids - set(incoming_ids)) if payload.mode == "replace" else []
    existing_accounts = {acc.id for acc in state.repo.list_accounts()}
    missing_accounts = sorted(
        {wf.account_id for wf in parsed.workflows if wf.account_id not in existing_accounts}
    )

    if not payload.dry_run:
        settings = state.repo.get_settings()
        if payload.mode == "replace":
            state.repo.replace_all_workflows(
                [workflow_config_to_dict(wf) for wf in parsed.workflows],
                timezone=parsed.app.timezone,
                step_timeout=parsed.app.step_timeout,
            )
        else:
            state.repo.update_settings(
                timezone=parsed.app.timezone,
                step_timeout=parsed.app.step_timeout,
                run_retention_days=settings.run_retention_days,
                run_retention_max=settings.run_retention_max,
            )
            for wf in parsed.workflows:
                doc = workflow_config_to_dict(wf)
                existing_record = state.repo.get_workflow(wf.id)
                state.repo.upsert_workflow(
                    workflow_id=wf.id,
                    name=existing_record.name if existing_record else wf.id,
                    description=existing_record.description if existing_record else "",
                    account_id=wf.account_id,
                    target=wf.target,
                    enabled=existing_record.enabled if existing_record else True,
                    times=doc["times"],
                    steps=doc["steps"],
                )
        state.scheduler.notify_config_changed()

    return {
        "dry_run": payload.dry_run,
        "mode": payload.mode,
        "timezone": parsed.app.timezone,
        "step_timeout": parsed.app.step_timeout,
        "total_workflows": len(parsed.workflows),
        "created": created,
        "updated": updated,
        "removed": removed,
        "missing_accounts": missing_accounts,
    }


@router.get("/config/export-toml")
def export_toml(
    _: Annotated[AuthContext, Depends(require_admin)],
    state: Annotated[AppState, Depends(get_app_state)],
) -> Response:
    settings = state.repo.get_settings()
    workflows = state.repo.list_workflows()
    try:
        toml_text = dump_config_toml(settings, workflows)
    except ConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"当前配置存在错误，无法导出: {exc}",
        ) from exc
    return Response(
        content=toml_text,
        media_type="application/toml; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="config.toml"'},
    )
