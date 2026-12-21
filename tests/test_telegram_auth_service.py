from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from telethon.errors import SessionPasswordNeededError

from checkgram.auth import SessionStore
from checkgram.db import DatabaseRepository, create_db_engine, init_db
from checkgram.errors import AuthError
from checkgram.security import SecretBox
from checkgram.service import (
    AuthFlowConflictError,
    AuthFlowNotFoundError,
    CredentialsService,
    TelegramAuthManager,
)


class FakeSession:
    def __init__(self, saved: str = "fake-session-token-999999") -> None:
        self._saved = saved

    def save(self) -> str:
        return self._saved


class FakeClient:
    def __init__(
        self,
        _session: Any,
        _api_id: int,
        _api_hash: str,
        *,
        require_2fa: bool = False,
        authorized: bool = True,
        entity_error: Exception | None = None,
    ) -> None:
        self.session = FakeSession()
        self.require_2fa = require_2fa
        self.authorized = authorized
        self.entity_error = entity_error
        self.connected = False
        self.sent_messages: list[Any] = []
        self._password_pending = False

    async def connect(self) -> None:
        self.connected = True

    async def disconnect(self) -> None:
        self.connected = False

    async def send_code_request(self, _phone: str) -> None:
        return None

    async def sign_in(
        self,
        phone: str | None = None,
        code: str | None = None,
        *,
        password: str | None = None,
    ) -> None:
        if password is not None:
            if password != "good-2fa":
                raise ValueError("bad password")
            self._password_pending = False
            return
        if self.require_2fa:
            self._password_pending = True
            raise SessionPasswordNeededError(request=None)
        if code != "12345":
            raise ValueError("bad code")

    async def is_user_authorized(self) -> bool:
        return self.authorized and not self._password_pending

    async def get_me(self) -> Any:
        return SimpleNamespace(username="alice_demo", phone="8613800138000", id=123456789)

    async def get_entity(self, target: str) -> Any:
        if self.entity_error is not None:
            raise self.entity_error
        return SimpleNamespace(username=target.lstrip("@"), title="Demo Bot")

    async def send_message(self, target: str, text: str) -> None:
        self.sent_messages.append((target, text))


def _make_manager(
    tmp_path: Path,
    client_factory: Any,
) -> tuple[DatabaseRepository, TelegramAuthManager]:
    engine = create_db_engine(tmp_path)
    init_db(engine)
    repo = DatabaseRepository(engine)
    box = SecretBox.from_env_or_data_dir(tmp_path, environment={})
    creds = CredentialsService(
        repo,
        box,
        environment={"TELEGRAM_API_ID": "12345", "TELEGRAM_API_HASH": "secret-api-hash"},
    )
    manager = TelegramAuthManager(
        repo=repo,
        credentials_service=creds,
        data_dir=tmp_path,
        client_factory=client_factory,
        session_parser=lambda raw: raw,
    )
    return repo, manager


def test_interactive_login_with_2fa_and_verify(tmp_path: Path) -> None:
    created: list[FakeClient] = []

    def factory(session: Any, api_id: int, api_hash: str) -> FakeClient:
        client = FakeClient(session, api_id, api_hash, require_2fa=True)
        created.append(client)
        return client

    async def scenario() -> None:
        repo, manager = _make_manager(tmp_path, factory)
        started = await manager.start_login(
            account_id="primary",
            phone="+8613800138000",
            display_name="主账号",
        )
        assert started["stage"] == "awaiting_code"

        step2 = await manager.verify_code(started["flow_id"], "12345")
        assert step2["stage"] == "awaiting_password"

        completed = await manager.verify_password(started["flow_id"], "good-2fa")
        assert completed["stage"] == "completed"
        assert completed["session_status"] == "ready"
        assert "@alice_demo" in completed["identity_label"]
        assert "13800138000" not in completed["identity_label"]

        session_file = SessionStore(tmp_path).path_for("primary")
        assert session_file.exists()
        assert (session_file.stat().st_mode & 0o777) == 0o600
        assert repo.get_account("primary") is not None

        # Overwrite protection
        with pytest.raises(AuthFlowConflictError):
            await manager.start_login(account_id="primary", phone="+8613800138000")

        # Verify session connectivity
        verified = await manager.verify_account_session("primary")
        assert verified["session_status"] == "ready"

        # Test target without sending any message
        target_res = await manager.test_workflow_target(account_id="primary", target="@demo_bot")
        assert target_res["reachable"] is True
        assert target_res["display_label"] == "@demo_bot"
        assert all(not c.sent_messages for c in created)
        assert all(not c.connected for c in created)

    asyncio.run(scenario())


def test_import_session_rejects_unauthorized_and_accepts_valid(tmp_path: Path) -> None:
    def unauthorized_factory(session: Any, api_id: int, api_hash: str) -> FakeClient:
        return FakeClient(session, api_id, api_hash, authorized=False)

    def authorized_factory(session: Any, api_id: int, api_hash: str) -> FakeClient:
        return FakeClient(session, api_id, api_hash, authorized=True)

    async def scenario() -> None:
        _, bad_mgr = _make_manager(tmp_path, unauthorized_factory)
        with pytest.raises(AuthError):
            await bad_mgr.import_session(account_id="acc2", string_session="invalid-session")
        assert not SessionStore(tmp_path).path_for("acc2").exists()

        repo, good_mgr = _make_manager(tmp_path, authorized_factory)
        result = await good_mgr.import_session(
            account_id="acc2",
            string_session="valid-string-session-abc",
            display_name="导入号",
        )
        assert result["session_status"] == "ready"
        assert "valid-string-session-abc" not in str(result)
        assert repo.get_account("acc2") is not None

        api_test = await good_mgr.test_api_credentials(api_id=999, api_hash="cand-hash")
        assert api_test["reachable"] is True
        assert "cand-hash" not in str(api_test)

    asyncio.run(scenario())


def test_import_session_rejects_malformed_string_session(tmp_path: Path) -> None:
    def authorized_factory(session: Any, api_id: int, api_hash: str) -> FakeClient:
        return FakeClient(session, api_id, api_hash, authorized=True)

    async def scenario() -> None:
        engine = create_db_engine(tmp_path)
        init_db(engine)
        repo = DatabaseRepository(engine)
        box = SecretBox.from_env_or_data_dir(tmp_path, environment={})
        creds = CredentialsService(
            repo,
            box,
            environment={"TELEGRAM_API_ID": "12345", "TELEGRAM_API_HASH": "secret-api-hash"},
        )
        # Uses default Telethon StringSession parser
        manager = TelegramAuthManager(
            repo=repo,
            credentials_service=creds,
            data_dir=tmp_path,
            client_factory=authorized_factory,
        )
        with pytest.raises(AuthError, match="格式无效"):
            await manager.import_session(account_id="bad", string_session="not-a-valid-session")

    asyncio.run(scenario())


def test_expired_auth_flow_disconnects_client(tmp_path: Path) -> None:
    created: list[FakeClient] = []

    def factory(session: Any, api_id: int, api_hash: str) -> FakeClient:
        client = FakeClient(session, api_id, api_hash)
        created.append(client)
        return client

    async def scenario() -> None:
        engine = create_db_engine(tmp_path)
        init_db(engine)
        repo = DatabaseRepository(engine)
        box = SecretBox.from_env_or_data_dir(tmp_path, environment={})
        creds = CredentialsService(
            repo,
            box,
            environment={"TELEGRAM_API_ID": "12345", "TELEGRAM_API_HASH": "secret-api-hash"},
        )
        manager = TelegramAuthManager(
            repo=repo,
            credentials_service=creds,
            data_dir=tmp_path,
            client_factory=factory,
            session_parser=lambda raw: raw,
            flow_ttl_seconds=0.01,
        )
        started = await manager.start_login(account_id="expiring", phone="+8613800138001")
        assert len(created) == 1
        assert created[0].connected is True

        await asyncio.sleep(0.03)
        with pytest.raises(AuthFlowNotFoundError):
            await manager.verify_code(started["flow_id"], "12345")
        assert created[0].connected is False

    asyncio.run(scenario())
