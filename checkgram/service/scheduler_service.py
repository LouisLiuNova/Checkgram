"""Hot-reloading, globally serialized scheduler service for the Web panel."""

from __future__ import annotations

import asyncio
import contextlib
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from telethon import TelegramClient

from ..auth import ApiCredentials, ClientFactory
from ..config import Config, WorkflowConfig
from ..config_codec import records_to_config, workflow_record_to_config
from ..db.models import WorkflowRecord
from ..db.repository import DatabaseRepository
from ..errors import AuthError, ConfigError
from ..locks import LockBusyError
from ..runtime import RoundEventObserver, run_configured_round
from ..scheduler import RoundResult, next_scheduled_at
from ..workflow import StepObservation, WorkflowOutcome
from .credentials import CredentialsService
from .event_bus import EventBus

RoundRunnerFunc = Callable[
    [Config, WorkflowConfig, Path, ApiCredentials, RoundEventObserver | None],
    Awaitable[RoundResult],
]


@dataclass(slots=True)
class ManualQueueItem:
    run_id: str
    workflow_id: str


class SchedulerService:
    """Runs scheduled and manual workflows serially with instant config hot-reload."""

    def __init__(
        self,
        *,
        repo: DatabaseRepository,
        credentials_service: CredentialsService,
        event_bus: EventBus,
        data_dir: Path,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        round_runner: RoundRunnerFunc | None = None,
        client_factory: ClientFactory = TelegramClient,
    ) -> None:
        self.repo = repo
        self.credentials_service = credentials_service
        self.event_bus = event_bus
        self.data_dir = data_dir
        self._clock = clock
        self._client_factory = client_factory
        self._round_runner = round_runner

        self._wake_event = asyncio.Event()
        self._stop_requested = False
        self._task: asyncio.Task[None] | None = None
        self._manual_queue: deque[ManualQueueItem] = deque()
        self._current_run_id: str | None = None
        self._current_workflow_id: str | None = None
        self._current_trigger_type: str | None = None
        self._last_error: str | None = None

    @property
    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self) -> None:
        if self.is_running:
            return
        self._stop_requested = False
        self._task = asyncio.create_task(self._loop(), name="checkgram-scheduler")
        self._publish_state()

    async def stop(self) -> None:
        self._stop_requested = True
        self._wake_event.set()
        task = self._task
        self._task = None
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self._publish_state()

    def notify_config_changed(self) -> None:
        """Wake the scheduling loop immediately so changes take effect without restart."""
        self._wake_event.set()
        self._publish_state()

    def enqueue_manual_run(self, workflow_id: str) -> dict[str, Any]:
        record = self.repo.get_workflow(workflow_id)
        if record is None:
            raise KeyError(workflow_id)
        run_id = uuid4().hex
        run = self.repo.create_run(
            run_id=run_id,
            workflow_id=record.id,
            workflow_name_snapshot=record.name or record.id,
            account_id=record.account_id,
            trigger_type="manual",
            status="queued",
        )
        self._manual_queue.append(ManualQueueItem(run_id=run.id, workflow_id=record.id))
        self.event_bus.publish(
            "run_updated",
            {
                "run_id": run.id,
                "workflow_id": run.workflow_id,
                "status": run.status,
                "trigger_type": run.trigger_type,
            },
        )
        self._wake_event.set()
        self._publish_state()
        return {"run_id": run.id, "status": run.status}

    def cancel_queued_run(self, run_id: str) -> bool:
        target = next((item for item in self._manual_queue if item.run_id == run_id), None)
        if target is None:
            return False
        self._manual_queue.remove(target)
        updated = self.repo.cancel_queued_run(run_id)
        if updated is None:
            return False
        self.event_bus.publish(
            "run_updated",
            {
                "run_id": updated.id,
                "workflow_id": updated.workflow_id,
                "status": updated.status,
                "trigger_type": updated.trigger_type,
            },
        )
        self._publish_state()
        return True

    def get_status_snapshot(self) -> dict[str, Any]:
        now = self._clock().astimezone(UTC)
        next_info = self._compute_next_trigger(now)
        if not self.is_running:
            state = "stopped"
        elif self._current_run_id is not None:
            state = "busy"
        else:
            state = "idle"
        return {
            "state": state,
            "current_run_id": self._current_run_id,
            "current_workflow_id": self._current_workflow_id,
            "current_trigger_type": self._current_trigger_type,
            "queue_length": len(self._manual_queue),
            "last_error": self._last_error,
            "next_trigger": next_info,
        }

    def get_upcoming_schedules(self, *, hours: int = 24, limit: int = 20) -> list[dict[str, Any]]:
        now = self._clock().astimezone(UTC)
        horizon = now + timedelta(hours=hours)
        settings = self.repo.get_settings()
        workflows = self.repo.list_workflows(enabled_only=True)
        items: list[tuple[datetime, dict[str, Any]]] = []
        for record in workflows:
            try:
                wf = workflow_record_to_config(
                    record,
                    default_timeout=settings.step_timeout,
                    timezone=settings.timezone,
                )
            except ConfigError:
                continue
            cursor = now
            # Walk strict future triggers within the horizon window.
            for _ in range(10):
                candidate = next_scheduled_at(cursor, wf, settings.timezone)
                if candidate > horizon:
                    break
                items.append(
                    (
                        candidate,
                        {
                            "workflow_id": record.id,
                            "workflow_name": record.name or record.id,
                            "account_id": record.account_id,
                            "target": record.target,
                            "scheduled_at": candidate.isoformat(),
                        },
                    )
                )
                cursor = candidate
        items.sort(key=lambda pair: pair[0])
        return [entry for _, entry in items[:limit]]

    def next_run_map(self) -> dict[str, str]:
        now = self._clock().astimezone(UTC)
        settings = self.repo.get_settings()
        result: dict[str, str] = {}
        for record in self.repo.list_workflows(enabled_only=True):
            try:
                wf = workflow_record_to_config(
                    record,
                    default_timeout=settings.step_timeout,
                    timezone=settings.timezone,
                )
                result[record.id] = next_scheduled_at(now, wf, settings.timezone).isoformat()
            except ConfigError:
                continue
        return result

    def _compute_next_trigger(self, now: datetime) -> dict[str, Any] | None:
        upcoming = self.get_upcoming_schedules(hours=24 * 366, limit=1)
        if not upcoming:
            return None
        return upcoming[0]

    def _publish_state(self) -> None:
        self.event_bus.publish("scheduler_state", self.get_status_snapshot())

    async def _loop(self) -> None:
        while not self._stop_requested:
            self._wake_event.clear()
            if self._manual_queue:
                item = self._manual_queue.popleft()
                await self._execute_manual_item(item)
                continue

            now = self._clock().astimezone(UTC)
            settings = self.repo.get_settings()
            records = self.repo.list_workflows(enabled_only=True)
            if not records:
                await self._wait_or_wake(None)
                continue

            candidates: list[tuple[datetime, WorkflowRecord, WorkflowConfig]] = []
            for record in records:
                try:
                    wf = workflow_record_to_config(
                        record,
                        default_timeout=settings.step_timeout,
                        timezone=settings.timezone,
                    )
                    due_at = next_scheduled_at(now, wf, settings.timezone)
                    candidates.append((due_at, record, wf))
                except ConfigError:
                    continue

            if not candidates:
                await self._wait_or_wake(None)
                continue

            next_due = min(item[0] for item in candidates)
            wait_seconds = max(0.0, (next_due - now).total_seconds())
            if wait_seconds > 0:
                woke_early = await self._wait_or_wake(wait_seconds)
                if woke_early or self._stop_requested:
                    continue

            current = self._clock().astimezone(UTC)
            due_items = sorted(
                (item for item in candidates if item[0] <= current),
                key=lambda item: (item[0], item[1].id),
            )
            for due_at, record, wf in due_items:
                if self._stop_requested:
                    return
                if self._wake_event.is_set():
                    latest_record = self.repo.get_workflow(record.id)
                    if latest_record is None or not latest_record.enabled:
                        continue
                    latest_settings = self.repo.get_settings()
                    try:
                        latest_wf = workflow_record_to_config(
                            latest_record,
                            default_timeout=latest_settings.step_timeout,
                            timezone=latest_settings.timezone,
                        )
                    except ConfigError:
                        continue
                    scheduled_local = due_at.astimezone(ZoneInfo(latest_settings.timezone))
                    allowed_slots = {(t.hour, t.minute) for t in latest_wf.times}
                    if (scheduled_local.hour, scheduled_local.minute) not in allowed_slots:
                        continue
                    record = latest_record
                    wf = latest_wf
                await self._execute_workflow(
                    record=record,
                    workflow=wf,
                    trigger_type="scheduled",
                    run_id=None,
                )

    async def _wait_or_wake(self, timeout: float | None) -> bool:
        if timeout is None:
            await self._wake_event.wait()
            return True
        try:
            await asyncio.wait_for(self._wake_event.wait(), timeout=timeout)
            return True
        except TimeoutError:
            return False

    async def _execute_manual_item(self, item: ManualQueueItem) -> None:
        record = self.repo.get_workflow(item.workflow_id)
        if record is None:
            self.repo.mark_run_finished(
                item.run_id,
                status="failure",
                reason="workflow_deleted",
                failed_step_id=None,
                attempts=0,
            )
            return
        settings = self.repo.get_settings()
        try:
            wf = workflow_record_to_config(
                record,
                default_timeout=settings.step_timeout,
                timezone=settings.timezone,
            )
        except ConfigError as exc:
            self.repo.mark_run_started(item.run_id)
            self.repo.append_run_event(
                run_id=item.run_id,
                attempt_number=0,
                attempt_id="",
                step_id="-",
                action="validate",
                result="config_error",
                level="ERROR",
                message=str(exc),
            )
            self.repo.mark_run_finished(
                item.run_id,
                status="failure",
                reason="config_error",
                failed_step_id=None,
                attempts=0,
            )
            return
        await self._execute_workflow(
            record=record,
            workflow=wf,
            trigger_type="manual",
            run_id=item.run_id,
        )

    async def _execute_workflow(
        self,
        *,
        record: WorkflowRecord,
        workflow: WorkflowConfig,
        trigger_type: str,
        run_id: str | None,
    ) -> None:
        if run_id is None:
            run = self.repo.create_run(
                workflow_id=record.id,
                workflow_name_snapshot=record.name or record.id,
                account_id=record.account_id,
                trigger_type=trigger_type,
                status="running",
            )
            active_run_id = run.id
        else:
            started = self.repo.mark_run_started(run_id)
            if started is None:
                return
            active_run_id = started.id

        self._current_run_id = active_run_id
        self._current_workflow_id = record.id
        self._current_trigger_type = trigger_type
        self._publish_state()
        self.event_bus.publish(
            "run_updated",
            {
                "run_id": active_run_id,
                "workflow_id": record.id,
                "status": "running",
                "trigger_type": trigger_type,
            },
        )

        def _on_event(attempt_number: int, attempt_id: str, obs: StepObservation) -> None:
            evt = self.repo.append_run_event(
                run_id=active_run_id,
                attempt_number=attempt_number,
                attempt_id=attempt_id,
                step_id=obs.step_id,
                action=obs.action,
                result=obs.result,
                event_kind=obs.event_kind,
                level=obs.level,
                message=obs.message,
            )
            self.event_bus.publish(
                "run_event",
                {
                    "run_id": active_run_id,
                    "event": {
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
                    },
                },
            )

        settings = self.repo.get_settings()
        try:
            credentials = self.credentials_service.get_credentials()
            config = records_to_config(settings, [record])
            if self._round_runner is not None:
                round_result = await self._round_runner(
                    config, workflow, self.data_dir, credentials, _on_event
                )
            else:
                round_result = await run_configured_round(
                    config,
                    workflow,
                    self.data_dir,
                    credentials,
                    client_factory=self._client_factory,
                    on_event=_on_event,
                )
            outcome = round_result.outcome
            attempts = round_result.attempts
            self._last_error = None
        except (AuthError, ConfigError, LockBusyError, OSError) as exc:
            error_msg = str(exc)
            self._last_error = error_msg
            _on_event(
                0,
                "",
                StepObservation(
                    step_id="-",
                    action="setup",
                    result="auth_or_config_error",
                    event_kind=None,
                    level="ERROR",
                    message=error_msg,
                ),
            )
            outcome = WorkflowOutcome(
                status="failure",
                reason="auth_or_config_error",
                step_id="-",
            )
            attempts = 0
        except Exception as exc:  # pragma: no cover - defensive runtime isolation
            error_name = type(exc).__name__
            self._last_error = error_name
            _on_event(
                0,
                "",
                StepObservation(
                    step_id="-",
                    action="runtime",
                    result="unexpected_error",
                    event_kind=None,
                    level="ERROR",
                    message=f"执行异常: {error_name}",
                ),
            )
            outcome = WorkflowOutcome(
                status="failure",
                reason="unexpected_error",
                step_id="-",
            )
            attempts = 0
        finally:
            self._current_run_id = None
            self._current_workflow_id = None
            self._current_trigger_type = None

        finished = self.repo.mark_run_finished(
            active_run_id,
            status=outcome.status,
            reason=outcome.reason,
            failed_step_id=outcome.step_id if outcome.status == "failure" else None,
            attempts=attempts,
        )
        self.repo.prune_old_runs()
        if finished is not None:
            self.event_bus.publish(
                "run_updated",
                {
                    "run_id": finished.id,
                    "workflow_id": finished.workflow_id,
                    "status": finished.status,
                    "reason": finished.reason,
                    "attempts": finished.attempts,
                    "duration_ms": finished.duration_ms,
                },
            )
        self._publish_state()
