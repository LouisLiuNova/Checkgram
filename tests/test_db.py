from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from checkgram.auth import SessionStore
from checkgram.db import DatabaseRepository, RunListFilter, create_db_engine, init_db
from checkgram.db.models import ensure_utc


def _make_repo(tmp_path: Path) -> DatabaseRepository:
    engine = create_db_engine(tmp_path)
    init_db(engine)
    return DatabaseRepository(engine)


def test_init_db_sets_wal_and_singleton_settings(tmp_path: Path) -> None:
    engine = create_db_engine(tmp_path)
    init_db(engine)
    init_db(engine)  # Idempotent
    repo = DatabaseRepository(engine)
    settings = repo.get_settings()
    assert settings.id == 1
    assert settings.timezone == "Asia/Shanghai"
    assert settings.step_timeout == 30
    assert (tmp_path / "checkgram.db").exists()


def test_sync_existing_sessions_registers_and_marks_missing(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)
    store = SessionStore(tmp_path)
    store.write("primary", "fake-session-value-123456")

    repo.sync_existing_sessions(store)
    accounts = repo.list_accounts()
    assert [acc.id for acc in accounts] == ["primary"]
    assert accounts[0].session_status == "ready"

    store.path_for("primary").unlink()
    repo.sync_existing_sessions(store)
    updated = repo.get_account("primary")
    assert updated is not None
    assert updated.session_status == "missing"


def test_admin_sessions_and_revocation(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)
    assert not repo.has_admin()
    user = repo.create_admin("admin", "hashed-pw")
    assert repo.has_admin()
    assert user.id is not None

    future = datetime.now(UTC) + timedelta(hours=2)
    s1 = repo.create_session(user_id=user.id, token_hash="h1", csrf_token="c1", expires_at=future)
    s2 = repo.create_session(user_id=user.id, token_hash="h2", csrf_token="c2", expires_at=future)
    assert repo.get_active_session_by_token_hash("h1") is not None
    assert len(repo.list_active_sessions(user.id)) == 2

    repo.revoke_all_sessions(user.id, except_session_id=s1.id)
    assert repo.get_active_session_by_token_hash("h1") is not None
    assert repo.get_active_session_by_token_hash("h2") is None
    assert repo.revoke_session(s2.id, user_id=user.id)


def test_dashboard_stats_and_retention_pruning(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)
    repo.upsert_account("primary", display_name="主号", session_status="ready")
    repo.upsert_account("backup", display_name="备用", session_status="missing")
    repo.upsert_workflow(
        workflow_id="wf-a",
        name="签到A",
        description="",
        account_id="primary",
        target="@bot_a",
        enabled=True,
        times=["08:00"],
        steps=[{"id": "s1", "type": "send", "text": "/start", "next": "success"}],
    )
    repo.upsert_workflow(
        workflow_id="wf-b",
        name="签到B",
        description="",
        account_id="primary",
        target="@bot_b",
        enabled=False,
        times=["09:00"],
        steps=[{"id": "s1", "type": "send", "text": "/start", "next": "success"}],
    )

    run1 = repo.create_run(
        workflow_id="wf-a",
        workflow_name_snapshot="签到A",
        account_id="primary",
        trigger_type="scheduled",
        status="running",
    )
    repo.append_run_event(
        run_id=run1.id,
        attempt_number=1,
        attempt_id="att1",
        step_id="s1",
        action="send",
        result="step_ok",
        message="step succeeded",
    )
    repo.mark_run_finished(
        run1.id, status="success", reason="success", failed_step_id=None, attempts=1
    )

    run2 = repo.create_run(
        workflow_id="wf-a",
        workflow_name_snapshot="签到A",
        account_id="primary",
        trigger_type="manual",
        status="running",
    )
    repo.append_run_event(
        run_id=run2.id,
        attempt_number=1,
        attempt_id="att2",
        step_id="s2",
        action="click",
        result="button_missing",
        message="missing button",
    )
    repo.mark_run_finished(
        run2.id, status="failure", reason="button_missing", failed_step_id="s2", attempts=2
    )

    now = datetime.now(UTC)
    stats = repo.get_dashboard_stats(
        start_utc=now - timedelta(days=6),
        end_utc=now + timedelta(minutes=1),
        timezone="Asia/Shanghai",
    )
    assert stats["kpis"]["total_workflows"] == 2
    assert stats["kpis"]["enabled_workflows"] == 1
    assert stats["kpis"]["ready_accounts"] == 1
    assert stats["kpis"]["window_total_runs"] == 2
    assert stats["kpis"]["window_success_rate"] == 50.0

    wf_map = {item["state"]: item for item in stats["workflow_state_stats"]}
    assert wf_map["success"]["count"] == 1
    assert wf_map["failure"]["count"] == 1

    step_map = {item["state"]: item for item in stats["step_state_stats"]}
    assert step_map["step_ok"]["count"] == 1
    assert step_map["button_error"]["count"] == 1

    assert len(stats["daily_series"]) >= 7
    assert stats["workflow_run_ranking"][0]["workflow_id"] == "wf-a"
    assert stats["definition_by_account"][0]["account_id"] == "backup"
    assert stats["definition_by_account"][1]["enabled_count"] == 1
    assert stats["definition_by_account"][1]["disabled_count"] == 1

    runs, total = repo.list_runs(RunListFilter(status="failure"))
    assert total == 1
    assert runs[0].id == run2.id
    assert ensure_utc(runs[0].created_at).tzinfo is UTC

    pruned = repo.prune_old_runs(retention_days=90, max_runs=1)
    assert pruned == 1


def test_recover_interrupted_runs(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)
    running = repo.create_run(
        workflow_id="wf-a",
        workflow_name_snapshot="签到A",
        account_id="primary",
        trigger_type="scheduled",
        status="running",
    )
    queued = repo.create_run(
        workflow_id="wf-b",
        workflow_name_snapshot="签到B",
        account_id="primary",
        trigger_type="manual",
        status="queued",
    )
    done = repo.create_run(
        workflow_id="wf-c",
        workflow_name_snapshot="签到C",
        account_id="primary",
        trigger_type="scheduled",
        status="running",
    )
    repo.mark_run_finished(
        done.id, status="success", reason="success", failed_step_id=None, attempts=1
    )

    recovered = repo.recover_interrupted_runs()
    assert recovered == 2

    running_after = repo.get_run_with_events(running.id)
    assert running_after is not None
    assert running_after[0].status == "failure"
    assert running_after[0].reason == "interrupted_by_restart"
    assert running_after[0].finished_at is not None
    assert running_after[0].duration_ms is not None
    assert running_after[0].duration_ms >= 0

    queued_after = repo.get_run_with_events(queued.id)
    assert queued_after is not None
    assert queued_after[0].status == "failure"
    assert queued_after[0].reason == "interrupted_by_restart"
    assert queued_after[0].finished_at is not None

    done_after = repo.get_run_with_events(done.id)
    assert done_after is not None
    assert done_after[0].status == "success"
    assert done_after[0].reason == "success"

    assert repo.recover_interrupted_runs() == 0
