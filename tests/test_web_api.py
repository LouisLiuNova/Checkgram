from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pyotp
from fastapi.testclient import TestClient

from checkgram.auth import ApiCredentials, SessionStore
from checkgram.cli import main as cli_main
from checkgram.config import Config, WorkflowConfig
from checkgram.runtime import RoundEventObserver
from checkgram.scheduler import RoundResult
from checkgram.security import CSRF_HEADER_NAME
from checkgram.web.app import WebAppConfig, create_app
from checkgram.workflow import WorkflowOutcome


class DummyClient:
    def __init__(self, _session: Any, _api_id: int, _api_hash: str) -> None:
        self.session = SimpleNamespace(save=lambda: "dummy-session-string-xyz")

    async def connect(self) -> None:
        return None

    async def disconnect(self) -> None:
        return None

    async def send_code_request(self, _phone: str) -> None:
        return None

    async def sign_in(
        self, _phone: str | None = None, _code: str | None = None, *, password: str | None = None
    ) -> None:
        del password

    async def is_user_authorized(self) -> bool:
        return True

    async def get_me(self) -> Any:
        return SimpleNamespace(username="bot_tester", phone="8613900001111", id=99887766)

    async def get_entity(self, target: str) -> Any:
        return SimpleNamespace(username=target.lstrip("@"))


async def _dummy_runner(
    _cfg: Config,
    _wf: WorkflowConfig,
    _data_dir: Path,
    _creds: ApiCredentials,
    _on_event: RoundEventObserver | None,
) -> RoundResult:
    return RoundResult(
        outcome=WorkflowOutcome(status="success", reason="success", step_id="s1"),
        attempts=1,
    )


def _create_test_client(tmp_path: Path, *, static_dir: Path | None = None) -> TestClient:
    legacy = tmp_path / "legacy.toml"
    legacy.write_text(
        """
[app]
timezone = "Asia/Shanghai"
step_timeout = 30

[[workflows]]
id = "daily-checkin"
account = "primary"
target = "@target_bot"
times = ["08:00"]

[[workflows.steps]]
id = "start"
type = "send"
text = "/start"
next = "success"
""",
        encoding="utf-8",
    )
    app_cfg = WebAppConfig(
        data_dir=tmp_path,
        static_dir=static_dir,
        legacy_config_path=legacy,
        setup_token="setup-secret-123",
        enable_service_lock=False,
        enable_scheduler=False,
        login_rate_limit=5,
        client_factory=DummyClient,
        session_parser=lambda raw: raw,
        round_runner=_dummy_runner,
    )
    app = create_app(app_cfg)
    return TestClient(app)


def test_full_web_api_flow_and_security(tmp_path: Path) -> None:
    static_dir = tmp_path / "web-dist"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<html><body>Checkgram SPA</body></html>")

    with _create_test_client(tmp_path, static_dir=static_dir) as client:
        # 1. Public health probe & security headers
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}
        assert health.headers["x-content-type-options"] == "nosniff"
        assert health.headers["x-frame-options"] == "DENY"
        assert "worker-src 'self'" in health.headers["content-security-policy"]

        # SPA static serving works
        spa = client.get("/dashboard")
        assert spa.status_code == 200
        assert "Checkgram SPA" in spa.text

        # Unauthenticated access rejected
        assert client.get("/api/v1/dashboard/overview").status_code == 401

        # 2. Setup token protection & initialization
        status_resp = client.get("/api/v1/setup/status")
        assert status_resp.json()["initialized"] is False
        assert status_resp.json()["has_legacy_config"] is True

        bad_init = client.post(
            "/api/v1/setup/initialize",
            json={
                "setup_token": "wrong",
                "username": "admin",
                "password": "StrongPassword!123",
            },
        )
        assert bad_init.status_code == 403

        init_resp = client.post(
            "/api/v1/setup/initialize",
            json={
                "setup_token": "setup-secret-123",
                "username": "admin",
                "password": "StrongPassword!123",
                "timezone": "Asia/Shanghai",
                "import_legacy_config": True,
            },
        )
        assert init_resp.status_code == 200
        csrf = init_resp.json()["csrf_token"]
        assert init_resp.json()["imported_workflows"] == 1
        headers = {CSRF_HEADER_NAME: csrf}

        # CSRF required on mutations
        assert (
            client.put(
                "/api/v1/settings",
                json={
                    "timezone": "UTC",
                    "step_timeout": 30,
                    "run_retention_days": 90,
                    "run_retention_max": 5000,
                },
            ).status_code
            == 403
        )

        # 3. Telegram API credential management (masked, never plaintext)
        save_api = client.put(
            "/api/v1/settings/telegram-api",
            headers=headers,
            json={"api_id": 123456, "api_hash": "super-secret-api-hash-9999"},
        )
        assert save_api.status_code == 200
        assert save_api.json()["source"] == "database"
        assert "super-secret-api-hash-9999" not in save_api.text
        assert save_api.json()["api_hash_masked"].endswith("9999")

        test_api = client.post("/api/v1/settings/telegram-api/test", headers=headers, json={})
        assert test_api.status_code == 200
        assert test_api.json()["reachable"] is True

        # 4. Import StringSession account + verify + test target + delete protection
        imp_acc = client.post(
            "/api/v1/accounts/import-session",
            headers=headers,
            json={
                "account_id": "primary",
                "display_name": "主账号",
                "string_session": "my-private-session-token-secret",
            },
        )
        assert imp_acc.status_code == 201
        assert "my-private-session-token-secret" not in imp_acc.text
        assert SessionStore(tmp_path).path_for("primary").exists()

        # Referenced by daily-checkin -> 409 conflict
        del_acc = client.delete("/api/v1/accounts/primary", headers=headers)
        assert del_acc.status_code == 409
        assert "daily-checkin" in del_acc.json()["detail"]["workflows"]

        verify_acc = client.post("/api/v1/accounts/primary/verify", headers=headers)
        assert verify_acc.status_code == 200
        assert verify_acc.json()["session_status"] == "ready"

        test_target = client.post(
            "/api/v1/workflows/test-target",
            headers=headers,
            json={"account_id": "primary", "target": "@target_bot"},
        )
        assert test_target.status_code == 200
        assert test_target.json()["reachable"] is True

        # 5. Workflow validation, CRUD, manual trigger, TOML export/import
        invalid_wf = client.post(
            "/api/v1/workflows/validate",
            headers=headers,
            json={
                "id": "bad-wf",
                "account_id": "primary",
                "target": "@bot",
                "times": ["8:00"],
                "steps": [{"id": "s1", "type": "send", "text": "/hi", "next": "success"}],
            },
        )
        assert invalid_wf.status_code == 200
        assert invalid_wf.json()["valid"] is False
        assert invalid_wf.json()["errors"][0]["path"] == "times[0]"

        exported = client.get("/api/v1/config/export-toml")
        assert exported.status_code == 200
        assert "daily-checkin" in exported.text

        dry_import = client.post(
            "/api/v1/config/import-toml",
            headers=headers,
            json={"toml_text": exported.text, "mode": "merge", "dry_run": True},
        )
        assert dry_import.status_code == 200
        assert dry_import.json()["updated"] == ["daily-checkin"]

        queued = client.post("/api/v1/workflows/daily-checkin/run", headers=headers)
        assert queued.status_code == 202
        run_id = queued.json()["run_id"]
        cancelled = client.post(f"/api/v1/runs/{run_id}/cancel", headers=headers)
        assert cancelled.status_code == 200

        # 6. Dashboard DolphinScheduler overview & SSE once stream
        overview = client.get("/api/v1/dashboard/overview?range=7d")
        assert overview.status_code == 200
        body = overview.json()
        assert "workflow_state_stats" in body
        assert "step_state_stats" in body
        assert "daily_series" in body
        assert "definition_by_account" in body
        assert "workflow_run_ranking" in body
        assert len(body["daily_series"]) == 7

        sse = client.get("/api/v1/events/stream?once=true")
        assert sse.status_code == 200
        assert "event: scheduler_state" in sse.text

        # 7. Enable TOTP 2FA, logout, login with 2FA
        totp_setup = client.post("/api/v1/security/totp/setup", headers=headers)
        assert totp_setup.status_code == 200
        secret = totp_setup.json()["secret"]
        code = pyotp.TOTP(secret).now()
        totp_enable = client.post(
            "/api/v1/security/totp/enable",
            headers=headers,
            json={"secret": secret, "code": code},
        )
        assert totp_enable.status_code == 200
        recovery_codes = totp_enable.json()["recovery_codes"]
        assert len(recovery_codes) == 8

        assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200

        login_step1 = client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "StrongPassword!123"},
        )
        assert login_step1.status_code == 200
        assert login_step1.json()["status"] == "totp_required"

        login_step2 = client.post(
            "/api/v1/auth/login/totp",
            json={
                "challenge_token": login_step1.json()["challenge_token"],
                "code": recovery_codes[0],
            },
        )
        assert login_step2.status_code == 200
        assert login_step2.json()["used_recovery_code"] is True

        # Active sessions list
        sessions = client.get("/api/v1/security/sessions")
        assert sessions.status_code == 200
        assert len(sessions.json()) == 1


def test_app_lifespan_recovers_interrupted_runs(tmp_path: Path) -> None:
    from checkgram.db import DatabaseRepository, create_db_engine, init_db

    engine = create_db_engine(tmp_path)
    init_db(engine)
    repo = DatabaseRepository(engine)
    stale_running = repo.create_run(
        workflow_id="daily-checkin",
        workflow_name_snapshot="每日签到",
        account_id="primary",
        trigger_type="scheduled",
        status="running",
    )
    stale_queued = repo.create_run(
        workflow_id="daily-checkin",
        workflow_name_snapshot="每日签到",
        account_id="primary",
        trigger_type="manual",
        status="queued",
    )

    with _create_test_client(tmp_path) as client:
        assert client.get("/api/v1/health").status_code == 200

    running_after = repo.get_run_with_events(stale_running.id)
    queued_after = repo.get_run_with_events(stale_queued.id)
    assert running_after is not None
    assert running_after[0].status == "failure"
    assert running_after[0].reason == "interrupted_by_restart"
    assert queued_after is not None
    assert queued_after[0].status == "failure"
    assert queued_after[0].reason == "interrupted_by_restart"


def test_cli_web_subcommand_help() -> None:
    try:
        cli_main(["web", "--help"])
    except SystemExit as exc:
        assert exc.code == 0
    else:
        raise AssertionError("expected --help to exit 0")
