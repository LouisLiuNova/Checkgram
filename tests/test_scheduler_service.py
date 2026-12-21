from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from checkgram.auth import ApiCredentials
from checkgram.config import Config, WorkflowConfig
from checkgram.db import DatabaseRepository, create_db_engine, init_db
from checkgram.runtime import RoundEventObserver
from checkgram.scheduler import RoundResult
from checkgram.security import SecretBox
from checkgram.service import CredentialsService, EventBus, SchedulerService
from checkgram.workflow import StepObservation, WorkflowOutcome


def _setup_service(
    tmp_path: Path,
    round_runner: Any,
) -> tuple[DatabaseRepository, EventBus, SchedulerService]:
    engine = create_db_engine(tmp_path)
    init_db(engine)
    repo = DatabaseRepository(engine)
    box = SecretBox.from_env_or_data_dir(tmp_path, environment={})
    creds = CredentialsService(
        repo,
        box,
        environment={"TELEGRAM_API_ID": "12345", "TELEGRAM_API_HASH": "test-hash"},
    )
    bus = EventBus()
    scheduler = SchedulerService(
        repo=repo,
        credentials_service=creds,
        event_bus=bus,
        data_dir=tmp_path,
        clock=lambda: datetime(2026, 12, 21, 0, 0, tzinfo=UTC),
        round_runner=round_runner,
    )
    return repo, bus, scheduler


def test_scheduler_manual_run_records_events_and_cancels_queued(tmp_path: Path) -> None:
    async def runner(
        _cfg: Config,
        _wf: WorkflowConfig,
        _data_dir: Path,
        _creds: ApiCredentials,
        on_event: RoundEventObserver | None,
    ) -> RoundResult:
        if on_event is not None:
            on_event(
                1,
                "att-1",
                StepObservation(
                    step_id="start",
                    action="send",
                    result="step_ok",
                    event_kind=None,
                    level="INFO",
                    message="step transitioned to result",
                ),
            )
            on_event(
                1,
                "att-1",
                StepObservation(
                    step_id="result",
                    action="wait",
                    result="success",
                    event_kind="new_message",
                    level="INFO",
                    message="workflow finished",
                ),
            )
        return RoundResult(
            outcome=WorkflowOutcome(status="success", reason="success", step_id="result"),
            attempts=1,
        )

    async def scenario() -> None:
        repo, bus, scheduler = _setup_service(tmp_path, runner)
        repo.upsert_workflow(
            workflow_id="daily",
            name="每日签到",
            description="",
            account_id="primary",
            target="@demo_bot",
            enabled=True,
            times=["23:59"],
            steps=[
                {"id": "start", "type": "send", "text": "/start", "next": "result"},
                {
                    "id": "result",
                    "type": "wait",
                    "cases": [
                        {"id": "ok", "match": "contains", "value": "成功", "next": "success"}
                    ],
                },
            ],
        )
        # Enqueue and cancel before scheduler starts.
        queued = scheduler.enqueue_manual_run("daily")
        assert scheduler.cancel_queued_run(queued["run_id"])
        cancelled = repo.get_run_with_events(queued["run_id"])
        assert cancelled is not None
        assert cancelled[0].status == "cancelled"

        # Enqueue and execute via scheduler loop.
        async with bus.subscribe() as queue:
            scheduler.start()
            manual = scheduler.enqueue_manual_run("daily")
            for _ in range(50):
                detail = repo.get_run_with_events(manual["run_id"])
                if detail is not None and detail[0].status == "success":
                    break
                await asyncio.sleep(0.02)
            await scheduler.stop()

            seen_types: set[str] = set()
            while not queue.empty():
                seen_types.add(queue.get_nowait()["type"])
            assert "run_event" in seen_types
            assert "run_updated" in seen_types

        final = repo.get_run_with_events(manual["run_id"])
        assert final is not None
        assert final[0].status == "success"
        assert final[0].attempts == 1
        assert [evt.result for evt in final[1]] == ["step_ok", "success"]

    asyncio.run(scenario())


def test_scheduler_idles_with_zero_workflows(tmp_path: Path) -> None:
    async def never_called(*_args: Any) -> RoundResult:
        raise AssertionError("should not run when there are no workflows")

    async def scenario() -> None:
        _, _, scheduler = _setup_service(tmp_path, never_called)
        scheduler.start()
        await asyncio.sleep(0.05)
        snap = scheduler.get_status_snapshot()
        assert snap["state"] == "idle"
        assert snap["next_trigger"] is None
        await scheduler.stop()

    asyncio.run(scenario())


def test_scheduler_keeps_remaining_due_workflows_on_wake(tmp_path: Path) -> None:
    now_box = [datetime(2026, 12, 21, 6, 59, 59, 950_000, tzinfo=UTC)]
    executed: list[str] = []
    manual_id_box: list[str] = []

    engine = create_db_engine(tmp_path)
    init_db(engine)
    repo = DatabaseRepository(engine)
    repo.update_settings(
        timezone="UTC",
        step_timeout=30,
        run_retention_days=90,
        run_retention_max=5000,
    )
    box = SecretBox.from_env_or_data_dir(tmp_path, environment={})
    creds = CredentialsService(
        repo,
        box,
        environment={"TELEGRAM_API_ID": "12345", "TELEGRAM_API_HASH": "test-hash"},
    )
    bus = EventBus()
    scheduler: SchedulerService

    async def runner(
        _cfg: Config,
        wf: WorkflowConfig,
        _data_dir: Path,
        _creds: ApiCredentials,
        _on_event: RoundEventObserver | None,
    ) -> RoundResult:
        executed.append(wf.id)
        if len(executed) == 1:
            # Advance past 07:00, disable wf-c, notify config change, and enqueue manual run.
            now_box[0] = datetime(2026, 12, 21, 7, 0, 10, tzinfo=UTC)
            repo.toggle_workflow("wf-c", False)
            scheduler.notify_config_changed()
            queued = scheduler.enqueue_manual_run("wf-a")
            manual_id_box.append(str(queued["run_id"]))
        return RoundResult(
            outcome=WorkflowOutcome(status="success", reason="success", step_id="s1"),
            attempts=1,
        )

    scheduler = SchedulerService(
        repo=repo,
        credentials_service=creds,
        event_bus=bus,
        data_dir=tmp_path,
        clock=lambda: now_box[0],
        round_runner=runner,
    )

    for wf_id in ("wf-a", "wf-b", "wf-c"):
        repo.upsert_workflow(
            workflow_id=wf_id,
            name=wf_id,
            description="",
            account_id="primary",
            target="@demo_bot",
            enabled=True,
            times=["07:00"],
            steps=[{"id": "s1", "type": "send", "text": "/start", "next": "success"}],
        )

    async def scenario() -> None:
        scheduler.start()
        # Let the loop compute 07:00:00 and enter its short sleep before moving the fake clock.
        await asyncio.sleep(0.01)
        now_box[0] = datetime(2026, 12, 21, 7, 0, 0, tzinfo=UTC)
        for _ in range(100):
            if manual_id_box:
                detail = repo.get_run_with_events(manual_id_box[0])
                if detail is not None and detail[0].status == "success":
                    break
            await asyncio.sleep(0.02)
        await scheduler.stop()

        assert executed == ["wf-a", "wf-b", "wf-a"]
        assert manual_id_box
        manual_detail = repo.get_run_with_events(manual_id_box[0])
        assert manual_detail is not None
        assert manual_detail[0].status == "success"
        assert manual_detail[0].trigger_type == "manual"

    asyncio.run(scenario())
