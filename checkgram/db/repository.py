"""Transactional repository for Checkgram's SQLite state and dashboard aggregations."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, delete, func
from sqlmodel import Session, select

from ..auth import SessionStore
from ..config import ACCOUNT_ID_RE
from ..logging import redact_text
from .models import (
    AdminUser,
    AppSettings,
    TelegramAccount,
    WebSession,
    WorkflowRecord,
    WorkflowRun,
    WorkflowRunEvent,
    ensure_utc,
    utc_now,
)

BUTTON_ERROR_RESULTS = frozenset({"button_missing", "button_ambiguous", "unsupported_button"})
WORKFLOW_STATE_ORDER = ("success", "failure", "running", "queued", "cancelled")
STEP_STATE_ORDER = (
    "step_ok",
    "timeout_next",
    "timeout",
    "unmatched",
    "button_error",
    "send_failed",
    "budget_exhausted",
)


@dataclass(frozen=True, slots=True)
class RunListFilter:
    workflow_id: str | None = None
    account_id: str | None = None
    status: str | None = None
    trigger_type: str | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    offset: int = 0
    limit: int = 50


def _classify_step_result(result: str) -> str | None:
    if result in BUTTON_ERROR_RESULTS:
        return "button_error"
    if result in STEP_STATE_ORDER:
        return result
    return None


def _compute_percentage(count: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round((count / total) * 100, 1)


class DatabaseRepository:
    """High-level atomic data access helpers over SQLite."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    # ------------------------------------------------------------------
    # Admin users
    # ------------------------------------------------------------------

    def has_admin(self) -> bool:
        with Session(self.engine) as session:
            count = session.exec(select(func.count()).select_from(AdminUser)).one()
            return int(count) > 0

    def get_admin_by_username(self, username: str) -> AdminUser | None:
        with Session(self.engine) as session:
            return session.exec(select(AdminUser).where(AdminUser.username == username)).first()

    def get_admin_by_id(self, user_id: int) -> AdminUser | None:
        with Session(self.engine) as session:
            return session.get(AdminUser, user_id)

    def create_admin(self, username: str, password_hash: str) -> AdminUser:
        now = utc_now()
        user = AdminUser(
            username=username.strip(),
            password_hash=password_hash,
            created_at=now,
            updated_at=now,
        )
        with Session(self.engine) as session:
            session.add(user)
            session.commit()
            session.refresh(user)
            return user

    def update_admin_password(self, user_id: int, password_hash: str) -> AdminUser | None:
        with Session(self.engine) as session:
            user = session.get(AdminUser, user_id)
            if user is None:
                return None
            user.password_hash = password_hash
            user.updated_at = utc_now()
            session.add(user)
            session.commit()
            session.refresh(user)
            return user

    def update_admin_totp(
        self,
        user_id: int,
        *,
        totp_secret_enc: str | None,
        totp_enabled: bool,
        recovery_codes_hashes: Sequence[str],
    ) -> AdminUser | None:
        with Session(self.engine) as session:
            user = session.get(AdminUser, user_id)
            if user is None:
                return None
            user.totp_secret_enc = totp_secret_enc
            user.totp_enabled = totp_enabled
            user.recovery_codes_hash_json = json.dumps(list(recovery_codes_hashes))
            user.updated_at = utc_now()
            session.add(user)
            session.commit()
            session.refresh(user)
            return user

    # ------------------------------------------------------------------
    # Web sessions
    # ------------------------------------------------------------------

    def create_session(
        self,
        *,
        user_id: int,
        token_hash: str,
        csrf_token: str,
        expires_at: datetime,
        ip_hint: str = "",
        user_agent: str = "",
    ) -> WebSession:
        now = utc_now()
        record = WebSession(
            id=uuid4().hex,
            user_id=user_id,
            token_hash=token_hash,
            csrf_token=csrf_token,
            ip_hint=ip_hint[:64],
            user_agent=user_agent[:256],
            created_at=now,
            last_seen_at=now,
            expires_at=ensure_utc(expires_at),
            revoked_at=None,
        )
        with Session(self.engine) as session:
            session.add(record)
            session.commit()
            session.refresh(record)
            return record

    def get_active_session_by_token_hash(self, token_hash: str) -> WebSession | None:
        now = utc_now()
        with Session(self.engine) as session:
            record = session.exec(
                select(WebSession).where(WebSession.token_hash == token_hash)
            ).first()
            if record is None or record.revoked_at is not None:
                return None
            if ensure_utc(record.expires_at) <= now:
                return None
            return record

    def touch_session(self, session_id: str) -> None:
        with Session(self.engine) as session:
            record = session.get(WebSession, session_id)
            if record is None or record.revoked_at is not None:
                return
            record.last_seen_at = utc_now()
            session.add(record)
            session.commit()

    def list_active_sessions(self, user_id: int) -> list[WebSession]:
        now = utc_now()
        with Session(self.engine) as session:
            rows = list(
                session.exec(
                    select(WebSession)
                    .where(WebSession.user_id == user_id)
                    .where(WebSession.revoked_at.is_(None))  # type: ignore[union-attr]
                ).all()
            )
        active = [row for row in rows if ensure_utc(row.expires_at) > now]
        active.sort(key=lambda item: ensure_utc(item.last_seen_at), reverse=True)
        return active

    def revoke_session(self, session_id: str, *, user_id: int | None = None) -> bool:
        with Session(self.engine) as session:
            record = session.get(WebSession, session_id)
            if record is None:
                return False
            if user_id is not None and record.user_id != user_id:
                return False
            if record.revoked_at is None:
                record.revoked_at = utc_now()
                session.add(record)
                session.commit()
            return True

    def revoke_all_sessions(self, user_id: int, *, except_session_id: str | None = None) -> int:
        now = utc_now()
        revoked = 0
        with Session(self.engine) as session:
            rows = list(
                session.exec(
                    select(WebSession)
                    .where(WebSession.user_id == user_id)
                    .where(WebSession.revoked_at.is_(None))  # type: ignore[union-attr]
                ).all()
            )
            for row in rows:
                if except_session_id is not None and row.id == except_session_id:
                    continue
                row.revoked_at = now
                session.add(row)
                revoked += 1
            session.commit()
        return revoked

    # ------------------------------------------------------------------
    # Global application settings
    # ------------------------------------------------------------------

    def get_settings(self) -> AppSettings:
        with Session(self.engine) as session:
            settings = session.get(AppSettings, 1)
            if settings is None:
                settings = AppSettings(id=1, updated_at=utc_now())
                session.add(settings)
                session.commit()
                session.refresh(settings)
            return settings

    def update_settings(
        self,
        *,
        timezone: str,
        step_timeout: int,
        run_retention_days: int,
        run_retention_max: int,
    ) -> AppSettings:
        with Session(self.engine) as session:
            settings = session.get(AppSettings, 1)
            if settings is None:
                settings = AppSettings(id=1)
            settings.timezone = timezone
            settings.step_timeout = step_timeout
            settings.run_retention_days = run_retention_days
            settings.run_retention_max = run_retention_max
            settings.updated_at = utc_now()
            session.add(settings)
            session.commit()
            session.refresh(settings)
            return settings

    def set_telegram_api_credentials(self, api_id: int, api_hash_enc: str) -> AppSettings:
        with Session(self.engine) as session:
            settings = session.get(AppSettings, 1)
            if settings is None:
                settings = AppSettings(id=1)
            settings.telegram_api_id = api_id
            settings.telegram_api_hash_enc = api_hash_enc
            settings.updated_at = utc_now()
            session.add(settings)
            session.commit()
            session.refresh(settings)
            return settings

    def clear_telegram_api_credentials(self) -> AppSettings:
        with Session(self.engine) as session:
            settings = session.get(AppSettings, 1)
            if settings is None:
                settings = AppSettings(id=1)
            settings.telegram_api_id = None
            settings.telegram_api_hash_enc = None
            settings.updated_at = utc_now()
            session.add(settings)
            session.commit()
            session.refresh(settings)
            return settings

    # ------------------------------------------------------------------
    # Telegram accounts metadata
    # ------------------------------------------------------------------

    def list_accounts(self) -> list[TelegramAccount]:
        with Session(self.engine) as session:
            rows = list(session.exec(select(TelegramAccount)).all())
        rows.sort(key=lambda item: item.id)
        return rows

    def get_account(self, account_id: str) -> TelegramAccount | None:
        with Session(self.engine) as session:
            return session.get(TelegramAccount, account_id)

    def upsert_account(
        self,
        account_id: str,
        *,
        display_name: str | None = None,
        identity_label: str | None = None,
        session_status: str | None = None,
        last_verified_at: datetime | None = None,
        update_last_verified: bool = False,
    ) -> TelegramAccount:
        now = utc_now()
        with Session(self.engine) as session:
            account = session.get(TelegramAccount, account_id)
            if account is None:
                account = TelegramAccount(
                    id=account_id,
                    display_name=display_name or "",
                    identity_label=identity_label or "",
                    session_status=session_status or "missing",
                    last_verified_at=ensure_utc(last_verified_at) if last_verified_at else None,
                    created_at=now,
                    updated_at=now,
                )
            else:
                if display_name is not None:
                    account.display_name = display_name
                if identity_label is not None:
                    account.identity_label = identity_label
                if session_status is not None:
                    account.session_status = session_status
                if update_last_verified:
                    account.last_verified_at = (
                        ensure_utc(last_verified_at) if last_verified_at else None
                    )
                account.updated_at = now
            session.add(account)
            session.commit()
            session.refresh(account)
            return account

    def delete_account(self, account_id: str) -> bool:
        with Session(self.engine) as session:
            account = session.get(TelegramAccount, account_id)
            if account is None:
                return False
            session.delete(account)
            session.commit()
            return True

    def sync_existing_sessions(self, store: SessionStore) -> None:
        """Register discovered *.session files and mark deleted files as missing."""
        discovered: set[str] = set()
        if store.data_dir.exists():
            for path in store.data_dir.glob("*.session"):
                if not path.is_file():
                    continue
                account_id = path.stem
                if not ACCOUNT_ID_RE.fullmatch(account_id):
                    continue
                try:
                    raw = path.read_text(encoding="utf-8").strip()
                except OSError:
                    continue
                if raw:
                    discovered.add(account_id)

        now = utc_now()
        with Session(self.engine) as session:
            existing = {row.id: row for row in session.exec(select(TelegramAccount)).all()}
            for account_id in discovered:
                row = existing.get(account_id)
                if row is None:
                    session.add(
                        TelegramAccount(
                            id=account_id,
                            display_name=account_id,
                            session_status="ready",
                            created_at=now,
                            updated_at=now,
                        )
                    )
                elif row.session_status == "missing":
                    row.session_status = "ready"
                    row.updated_at = now
                    session.add(row)
            for account_id, row in existing.items():
                if account_id not in discovered and row.session_status != "missing":
                    row.session_status = "missing"
                    row.updated_at = now
                    session.add(row)
            session.commit()

    # ------------------------------------------------------------------
    # Workflows
    # ------------------------------------------------------------------

    def list_workflows(self, *, enabled_only: bool = False) -> list[WorkflowRecord]:
        with Session(self.engine) as session:
            stmt = select(WorkflowRecord)
            if enabled_only:
                stmt = stmt.where(WorkflowRecord.enabled.is_(True))  # type: ignore[attr-defined]
            rows = list(session.exec(stmt).all())
        rows.sort(key=lambda item: item.id)
        return rows

    def get_workflow(self, workflow_id: str) -> WorkflowRecord | None:
        with Session(self.engine) as session:
            return session.get(WorkflowRecord, workflow_id)

    def upsert_workflow(
        self,
        *,
        workflow_id: str,
        name: str,
        description: str,
        account_id: str,
        target: str,
        enabled: bool,
        times: Sequence[str],
        steps: Sequence[dict[str, Any]],
    ) -> WorkflowRecord:
        now = utc_now()
        times_json = json.dumps(list(times), ensure_ascii=False)
        steps_json = json.dumps(list(steps), ensure_ascii=False)
        with Session(self.engine) as session:
            existing = session.get(WorkflowRecord, workflow_id)
            if existing is None:
                record = WorkflowRecord(
                    id=workflow_id,
                    name=name,
                    description=description,
                    account_id=account_id,
                    target=target,
                    enabled=enabled,
                    times_json=times_json,
                    steps_json=steps_json,
                    created_at=now,
                    updated_at=now,
                )
            else:
                record = existing
                record.name = name
                record.description = description
                record.account_id = account_id
                record.target = target
                record.enabled = enabled
                record.times_json = times_json
                record.steps_json = steps_json
                record.updated_at = now
            session.add(record)
            session.commit()
            session.refresh(record)
            return record

    def replace_all_workflows(
        self,
        workflows: Sequence[dict[str, Any]],
        *,
        timezone: str | None = None,
        step_timeout: int | None = None,
    ) -> list[WorkflowRecord]:
        """Atomically replace all workflow definitions and optionally global settings."""
        now = utc_now()
        saved: list[WorkflowRecord] = []
        with Session(self.engine) as session:
            if timezone is not None or step_timeout is not None:
                settings = session.get(AppSettings, 1) or AppSettings(id=1)
                if timezone is not None:
                    settings.timezone = timezone
                if step_timeout is not None:
                    settings.step_timeout = step_timeout
                settings.updated_at = now
                session.add(settings)
            session.exec(delete(WorkflowRecord))
            for item in workflows:
                record = WorkflowRecord(
                    id=str(item["id"]),
                    name=str(item.get("name") or item["id"]),
                    description=str(item.get("description") or ""),
                    account_id=str(item["account"]),
                    target=str(item["target"]),
                    enabled=bool(item.get("enabled", True)),
                    times_json=json.dumps(list(item["times"]), ensure_ascii=False),
                    steps_json=json.dumps(list(item["steps"]), ensure_ascii=False),
                    created_at=now,
                    updated_at=now,
                )
                session.add(record)
                saved.append(record)
            session.commit()
            for record in saved:
                session.refresh(record)
        return saved

    def delete_workflow(self, workflow_id: str) -> bool:
        with Session(self.engine) as session:
            record = session.get(WorkflowRecord, workflow_id)
            if record is None:
                return False
            session.delete(record)
            session.commit()
            return True

    def toggle_workflow(self, workflow_id: str, enabled: bool) -> WorkflowRecord | None:
        with Session(self.engine) as session:
            record = session.get(WorkflowRecord, workflow_id)
            if record is None:
                return None
            record.enabled = enabled
            record.updated_at = utc_now()
            session.add(record)
            session.commit()
            session.refresh(record)
            return record

    def workflows_referencing_account(self, account_id: str) -> list[str]:
        with Session(self.engine) as session:
            rows = list(
                session.exec(
                    select(WorkflowRecord.id).where(WorkflowRecord.account_id == account_id)
                ).all()
            )
        rows.sort()
        return rows

    # ------------------------------------------------------------------
    # Workflow runs and events
    # ------------------------------------------------------------------

    def create_run(
        self,
        *,
        workflow_id: str,
        workflow_name_snapshot: str,
        account_id: str,
        trigger_type: str,
        status: str = "queued",
        run_id: str | None = None,
    ) -> WorkflowRun:
        now = utc_now()
        run = WorkflowRun(
            id=run_id or uuid4().hex,
            workflow_id=workflow_id,
            workflow_name_snapshot=workflow_name_snapshot,
            account_id=account_id,
            trigger_type=trigger_type,
            status=status,
            started_at=now if status == "running" else None,
            created_at=now,
        )
        with Session(self.engine) as session:
            session.add(run)
            session.commit()
            session.refresh(run)
            return run

    def mark_run_started(self, run_id: str) -> WorkflowRun | None:
        now = utc_now()
        with Session(self.engine) as session:
            run = session.get(WorkflowRun, run_id)
            if run is None or run.status != "queued":
                return None
            run.status = "running"
            run.started_at = now
            session.add(run)
            session.commit()
            session.refresh(run)
            return run

    def mark_run_finished(
        self,
        run_id: str,
        *,
        status: str,
        reason: str,
        failed_step_id: str | None,
        attempts: int,
    ) -> WorkflowRun | None:
        now = utc_now()
        with Session(self.engine) as session:
            run = session.get(WorkflowRun, run_id)
            if run is None:
                return None
            run.status = status
            run.reason = reason
            run.failed_step_id = failed_step_id
            run.attempts = attempts
            run.finished_at = now
            if run.started_at is not None:
                delta_ms = int((now - ensure_utc(run.started_at)).total_seconds() * 1000)
                run.duration_ms = max(0, delta_ms)
            session.add(run)
            session.commit()
            session.refresh(run)
            return run

    def cancel_queued_run(self, run_id: str) -> WorkflowRun | None:
        now = utc_now()
        with Session(self.engine) as session:
            run = session.get(WorkflowRun, run_id)
            if run is None or run.status != "queued":
                return None
            run.status = "cancelled"
            run.reason = "cancelled_by_user"
            run.finished_at = now
            session.add(run)
            session.commit()
            session.refresh(run)
            return run

    def recover_interrupted_runs(self) -> int:
        """Mark leftover running/queued runs from a previous process as failed on startup."""
        now = utc_now()
        with Session(self.engine) as session:
            stale_runs = list(
                session.exec(
                    select(WorkflowRun).where(
                        WorkflowRun.status.in_(("running", "queued"))  # type: ignore[attr-defined]
                    )
                ).all()
            )
            if not stale_runs:
                return 0
            for run in stale_runs:
                run.status = "failure"
                run.reason = "interrupted_by_restart"
                run.finished_at = now
                if run.started_at is not None:
                    delta_ms = int((now - ensure_utc(run.started_at)).total_seconds() * 1000)
                    run.duration_ms = max(0, delta_ms)
                session.add(run)
            session.commit()
            return len(stale_runs)

    def append_run_event(
        self,
        *,
        run_id: str,
        attempt_number: int,
        attempt_id: str,
        step_id: str,
        action: str,
        result: str,
        event_kind: str | None = None,
        level: str = "INFO",
        message: str = "",
    ) -> WorkflowRunEvent:
        record = WorkflowRunEvent(
            run_id=run_id,
            attempt_number=attempt_number,
            attempt_id=attempt_id,
            step_id=step_id,
            action=action,
            result=result,
            event_kind=event_kind,
            level=level,
            message=redact_text(message)[:512],
            created_at=utc_now(),
        )
        with Session(self.engine) as session:
            session.add(record)
            session.commit()
            session.refresh(record)
            return record

    def get_run_with_events(self, run_id: str) -> tuple[WorkflowRun, list[WorkflowRunEvent]] | None:
        with Session(self.engine) as session:
            run = session.get(WorkflowRun, run_id)
            if run is None:
                return None
            events = list(
                session.exec(
                    select(WorkflowRunEvent)
                    .where(WorkflowRunEvent.run_id == run_id)
                    .order_by(WorkflowRunEvent.id)  # type: ignore[arg-type]
                ).all()
            )
            return run, events

    def get_latest_run_by_workflow(self) -> dict[str, WorkflowRun]:
        with Session(self.engine) as session:
            rows = list(
                session.exec(
                    select(WorkflowRun).order_by(WorkflowRun.created_at.desc())  # type: ignore[attr-defined]
                ).all()
            )
        latest: dict[str, WorkflowRun] = {}
        for row in rows:
            latest.setdefault(row.workflow_id, row)
        return latest

    def list_runs(self, flt: RunListFilter) -> tuple[list[WorkflowRun], int]:
        with Session(self.engine) as session:
            stmt = select(WorkflowRun)
            if flt.workflow_id:
                stmt = stmt.where(WorkflowRun.workflow_id == flt.workflow_id)
            if flt.account_id:
                stmt = stmt.where(WorkflowRun.account_id == flt.account_id)
            if flt.status:
                stmt = stmt.where(WorkflowRun.status == flt.status)
            if flt.trigger_type:
                stmt = stmt.where(WorkflowRun.trigger_type == flt.trigger_type)
            if flt.start_at is not None:
                stmt = stmt.where(WorkflowRun.created_at >= ensure_utc(flt.start_at))
            if flt.end_at is not None:
                stmt = stmt.where(WorkflowRun.created_at <= ensure_utc(flt.end_at))
            all_rows = list(
                session.exec(stmt.order_by(WorkflowRun.created_at.desc())).all()  # type: ignore[attr-defined]
            )
        total = len(all_rows)
        start = max(0, flt.offset)
        end = start + max(1, flt.limit)
        return all_rows[start:end], total

    def prune_old_runs(
        self, *, retention_days: int | None = None, max_runs: int | None = None
    ) -> int:
        settings = self.get_settings()
        keep_days = settings.run_retention_days if retention_days is None else retention_days
        keep_max = settings.run_retention_max if max_runs is None else max_runs
        cutoff = utc_now() - timedelta(days=max(1, keep_days))
        to_delete: set[str] = set()
        with Session(self.engine) as session:
            rows = list(
                session.exec(
                    select(WorkflowRun).order_by(WorkflowRun.created_at.desc())  # type: ignore[attr-defined]
                ).all()
            )
            for index, row in enumerate(rows):
                if row.status in {"queued", "running"}:
                    continue
                if ensure_utc(row.created_at) < cutoff or index >= max(1, keep_max):
                    to_delete.add(row.id)
            if to_delete:
                session.exec(
                    delete(WorkflowRunEvent).where(WorkflowRunEvent.run_id.in_(to_delete))  # type: ignore[attr-defined]
                )
                session.exec(
                    delete(WorkflowRun).where(WorkflowRun.id.in_(to_delete))  # type: ignore[attr-defined]
                )
                session.commit()
        return len(to_delete)

    # ------------------------------------------------------------------
    # Dashboard aggregations (DolphinScheduler-inspired)
    # ------------------------------------------------------------------

    def get_dashboard_stats(
        self,
        *,
        start_utc: datetime,
        end_utc: datetime,
        timezone: str,
    ) -> dict[str, Any]:
        zone = ZoneInfo(timezone)
        start = ensure_utc(start_utc)
        end = ensure_utc(end_utc)
        with Session(self.engine) as session:
            workflows = list(session.exec(select(WorkflowRecord)).all())
            accounts = list(session.exec(select(TelegramAccount)).all())
            runs_in_window = list(
                session.exec(
                    select(WorkflowRun)
                    .where(WorkflowRun.created_at >= start)
                    .where(WorkflowRun.created_at <= end)
                    .order_by(WorkflowRun.created_at.desc())  # type: ignore[attr-defined]
                ).all()
            )
            recent_runs = list(
                session.exec(
                    select(WorkflowRun)
                    .order_by(WorkflowRun.created_at.desc())  # type: ignore[attr-defined]
                    .limit(10)
                ).all()
            )
            run_ids = [run.id for run in runs_in_window]
            events_in_window: list[WorkflowRunEvent] = []
            if run_ids:
                events_in_window = list(
                    session.exec(
                        select(WorkflowRunEvent).where(
                            WorkflowRunEvent.run_id.in_(run_ids)  # type: ignore[attr-defined]
                        )
                    ).all()
                )

        # Workflow instance state distribution
        wf_state_counts: Counter[str] = Counter(run.status for run in runs_in_window)
        wf_total = len(runs_in_window)
        workflow_state_stats = [
            {
                "state": state,
                "count": int(wf_state_counts.get(state, 0)),
                "percentage": _compute_percentage(int(wf_state_counts.get(state, 0)), wf_total),
            }
            for state in WORKFLOW_STATE_ORDER
        ]

        # Step state distribution
        step_state_counts: Counter[str] = Counter()
        for evt in events_in_window:
            bucket = _classify_step_result(evt.result)
            if bucket is not None:
                step_state_counts[bucket] += 1
        step_total = sum(step_state_counts.values())
        step_state_stats = [
            {
                "state": state,
                "count": int(step_state_counts.get(state, 0)),
                "percentage": _compute_percentage(int(step_state_counts.get(state, 0)), step_total),
            }
            for state in STEP_STATE_ORDER
        ]

        # Daily series aligned to business timezone
        start_local_date = start.astimezone(zone).date()
        end_local_date = end.astimezone(zone).date()
        daily_buckets: dict[str, dict[str, int]] = {}
        cursor = start_local_date
        while cursor <= end_local_date:
            daily_buckets[cursor.isoformat()] = {"success": 0, "failure": 0, "other": 0}
            cursor += timedelta(days=1)
        for run in runs_in_window:
            day_key = ensure_utc(run.created_at).astimezone(zone).date().isoformat()
            if day_key not in daily_buckets:
                continue
            if run.status == "success":
                daily_buckets[day_key]["success"] += 1
            elif run.status == "failure":
                daily_buckets[day_key]["failure"] += 1
            else:
                daily_buckets[day_key]["other"] += 1

        daily_series: list[dict[str, Any]] = []
        for day_key in sorted(daily_buckets):
            bucket_data = daily_buckets[day_key]
            succ = bucket_data["success"]
            fail = bucket_data["failure"]
            finished_total = succ + fail
            daily_series.append(
                {
                    "date": day_key,
                    "total": succ + fail + bucket_data["other"],
                    "success": succ,
                    "failure": fail,
                    "success_rate": _compute_percentage(succ, finished_total),
                }
            )

        # Workflow definitions grouped by account
        def_by_account: dict[str, dict[str, int]] = defaultdict(
            lambda: {"enabled_count": 0, "disabled_count": 0}
        )
        for account in accounts:
            _ = def_by_account[account.id]
        for wf in workflows:
            if wf.enabled:
                def_by_account[wf.account_id]["enabled_count"] += 1
            else:
                def_by_account[wf.account_id]["disabled_count"] += 1
        definition_by_account = [
            {
                "account_id": account_id,
                "enabled_count": counts["enabled_count"],
                "disabled_count": counts["disabled_count"],
            }
            for account_id, counts in sorted(def_by_account.items())
        ]

        # Run comparison ranking grouped by workflow
        wf_names = {wf.id: (wf.name or wf.id) for wf in workflows}
        ranking_map: dict[str, dict[str, Any]] = {}
        for run in runs_in_window:
            entry = ranking_map.setdefault(
                run.workflow_id,
                {
                    "workflow_id": run.workflow_id,
                    "name": wf_names.get(
                        run.workflow_id, run.workflow_name_snapshot or run.workflow_id
                    ),
                    "success": 0,
                    "failure": 0,
                },
            )
            if run.status == "success":
                entry["success"] += 1
            elif run.status == "failure":
                entry["failure"] += 1
        workflow_run_ranking: list[dict[str, Any]] = []
        for entry in ranking_map.values():
            succ = int(entry["success"])
            fail = int(entry["failure"])
            workflow_run_ranking.append(
                {
                    "workflow_id": entry["workflow_id"],
                    "name": entry["name"],
                    "success": succ,
                    "failure": fail,
                    "success_rate": _compute_percentage(succ, succ + fail),
                }
            )
        workflow_run_ranking.sort(
            key=lambda item: (-(int(item["failure"])), -(int(item["success"])), item["workflow_id"])
        )

        # KPI summary
        finished_success = int(wf_state_counts.get("success", 0))
        finished_failure = int(wf_state_counts.get("failure", 0))
        enabled_wf = sum(1 for wf in workflows if wf.enabled)
        ready_accounts = sum(1 for acc in accounts if acc.session_status == "ready")

        return {
            "kpis": {
                "total_workflows": len(workflows),
                "enabled_workflows": enabled_wf,
                "disabled_workflows": len(workflows) - enabled_wf,
                "total_accounts": len(accounts),
                "ready_accounts": ready_accounts,
                "unhealthy_accounts": len(accounts) - ready_accounts,
                "window_total_runs": wf_total,
                "window_success_rate": _compute_percentage(
                    finished_success, finished_success + finished_failure
                ),
            },
            "workflow_state_stats": workflow_state_stats,
            "step_state_stats": step_state_stats,
            "daily_series": daily_series,
            "definition_by_account": definition_by_account,
            "workflow_run_ranking": workflow_run_ranking,
            "recent_runs": recent_runs,
            "account_health": sorted(accounts, key=lambda item: item.id),
        }
