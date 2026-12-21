"""Web-driven Telegram authentication state machine and connectivity probes."""

from __future__ import annotations

import asyncio
import contextlib
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
from typing import Any

from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError
from telethon.sessions import StringSession

from ..auth import ClientFactory, SessionParser, SessionStore, format_telegram_identity
from ..config import ACCOUNT_ID_RE
from ..db.models import utc_now
from ..db.repository import DatabaseRepository
from ..errors import AuthError
from ..locks import AccountLock, LockBusyError
from ..logging import register_secrets
from .credentials import CredentialsService

FLOW_TTL_SECONDS = 300.0
CLEANUP_INTERVAL_SECONDS = 30.0


class AuthFlowNotFoundError(AuthError):
    """Raised when an auth flow ID does not exist or has expired."""


class AuthFlowConflictError(AuthError):
    """Raised when an account session already exists or is currently locked."""


@dataclass(slots=True)
class _AuthFlowState:
    flow_id: str
    account_id: str
    display_name: str
    phone: str
    stage: str
    client: Any
    expires_at: float


class TelegramAuthManager:
    """Manages interactive Web logins, StringSession imports, and reachability checks."""

    def __init__(
        self,
        *,
        repo: DatabaseRepository,
        credentials_service: CredentialsService,
        data_dir: Path,
        client_factory: ClientFactory = TelegramClient,
        session_parser: SessionParser = StringSession,
        flow_ttl_seconds: float = FLOW_TTL_SECONDS,
    ) -> None:
        self.repo = repo
        self.credentials_service = credentials_service
        self.data_dir = data_dir
        self.store = SessionStore(data_dir)
        self._client_factory = client_factory
        self._session_parser = session_parser
        self.flow_ttl_seconds = flow_ttl_seconds
        self._flows: dict[str, _AuthFlowState] = {}
        self._cleanup_task: asyncio.Task[None] | None = None

    def start_cleanup_loop(self) -> None:
        if self._cleanup_task is not None and not self._cleanup_task.done():
            return
        self._cleanup_task = asyncio.create_task(self._cleanup_loop(), name="checkgram-auth-gc")

    async def stop(self) -> None:
        task = self._cleanup_task
        self._cleanup_task = None
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        for flow_id in list(self._flows):
            await self.cancel_flow(flow_id)

    def _validate_account_id(self, account_id: str) -> str:
        cleaned = account_id.strip()
        if not ACCOUNT_ID_RE.fullmatch(cleaned):
            raise AuthError("账号 ID 仅支持字母、数字、.、_、-，且以字母或数字开头（1-64 字符）")
        return cleaned

    def _ensure_overwrite_allowed(self, account_id: str, overwrite: bool) -> None:
        if self.store.read(account_id) is not None and not overwrite:
            raise AuthFlowConflictError(f"账号 {account_id!r} 已存在会话，请确认覆盖或更换账号 ID")

    @contextmanager
    def _acquire_account_lock_nonblocking(self, account_id: str) -> Iterator[None]:
        lock = AccountLock(self.data_dir, account_id)
        lock.blocking = False
        try:
            lock.__enter__()
        except LockBusyError as exc:
            raise AuthFlowConflictError(
                f"账号 {account_id!r} 正在执行任务或认证，请稍后重试"
            ) from exc
        try:
            yield
        finally:
            lock.__exit__(None, None, None)

    async def start_login(
        self,
        *,
        account_id: str,
        phone: str,
        display_name: str = "",
        overwrite: bool = False,
    ) -> dict[str, Any]:
        cleaned_id = self._validate_account_id(account_id)
        cleaned_phone = phone.strip()
        if not cleaned_phone:
            raise AuthError("手机号不能为空")
        register_secrets((cleaned_phone,))
        self._ensure_overwrite_allowed(cleaned_id, overwrite)
        creds = self.credentials_service.get_credentials()

        client = self._client_factory(StringSession(), creds.api_id, creds.api_hash)
        try:
            await client.connect()
            await client.send_code_request(cleaned_phone)
        except AuthError:
            await _safe_disconnect(client)
            raise
        except Exception as exc:
            await _safe_disconnect(client)
            raise AuthError(f"发送 Telegram 验证码失败: {type(exc).__name__}") from exc

        flow_id = secrets.token_urlsafe(16)
        expires_at = monotonic() + self.flow_ttl_seconds
        self._flows[flow_id] = _AuthFlowState(
            flow_id=flow_id,
            account_id=cleaned_id,
            display_name=display_name.strip() or cleaned_id,
            phone=cleaned_phone,
            stage="awaiting_code",
            client=client,
            expires_at=expires_at,
        )
        return {
            "flow_id": flow_id,
            "account_id": cleaned_id,
            "stage": "awaiting_code",
            "expires_in_seconds": int(self.flow_ttl_seconds),
        }

    async def verify_code(self, flow_id: str, code: str) -> dict[str, Any]:
        flow = await self._require_flow(flow_id, expected_stage="awaiting_code")
        cleaned_code = code.strip()
        if not cleaned_code:
            raise AuthError("验证码不能为空")
        try:
            await flow.client.sign_in(flow.phone, cleaned_code)
        except SessionPasswordNeededError:
            flow.stage = "awaiting_password"
            flow.expires_at = monotonic() + self.flow_ttl_seconds
            return {
                "flow_id": flow.flow_id,
                "account_id": flow.account_id,
                "stage": "awaiting_password",
                "expires_in_seconds": int(self.flow_ttl_seconds),
            }
        except Exception as exc:
            await self.cancel_flow(flow_id)
            raise AuthError(f"验证码校验失败: {type(exc).__name__}") from exc
        return await self._finalize_flow(flow)

    async def verify_password(self, flow_id: str, password: str) -> dict[str, Any]:
        flow = await self._require_flow(flow_id, expected_stage="awaiting_password")
        if not password:
            raise AuthError("2FA 密码不能为空")
        register_secrets((password,))
        try:
            await flow.client.sign_in(password=password)
        except Exception as exc:
            await self.cancel_flow(flow_id)
            raise AuthError(f"2FA 密码校验失败: {type(exc).__name__}") from exc
        return await self._finalize_flow(flow)

    async def cancel_flow(self, flow_id: str) -> bool:
        flow = self._flows.pop(flow_id, None)
        if flow is None:
            return False
        await _safe_disconnect(flow.client)
        return True

    async def import_session(
        self,
        *,
        account_id: str,
        string_session: str,
        display_name: str = "",
        overwrite: bool = False,
    ) -> dict[str, Any]:
        cleaned_id = self._validate_account_id(account_id)
        cleaned_session = string_session.strip()
        if not cleaned_session:
            raise AuthError("StringSession 不能为空")
        register_secrets((cleaned_session,))
        self._ensure_overwrite_allowed(cleaned_id, overwrite)
        creds = self.credentials_service.get_credentials()

        with self._acquire_account_lock_nonblocking(cleaned_id):
            try:
                parsed_session = self._session_parser(cleaned_session)
            except Exception as exc:
                raise AuthError(
                    "StringSession 格式无效，请确认粘贴的是完整的 Telethon 会话字符串"
                ) from exc
            client = self._client_factory(parsed_session, creds.api_id, creds.api_hash)
            try:
                await client.connect()
                if not await client.is_user_authorized():
                    raise AuthError("StringSession 未授权或已失效，请重新生成后再导入")
                identity = format_telegram_identity(await client.get_me())
                self.store.write(cleaned_id, cleaned_session)
                now = utc_now()
                account = self.repo.upsert_account(
                    cleaned_id,
                    display_name=display_name.strip() or cleaned_id,
                    identity_label=identity,
                    session_status="ready",
                    last_verified_at=now,
                    update_last_verified=True,
                )
            except AuthError:
                raise
            except Exception as exc:
                raise AuthError(f"校验 StringSession 失败: {type(exc).__name__}") from exc
            finally:
                await _safe_disconnect(client)

        return {
            "account_id": account.id,
            "display_name": account.display_name,
            "identity_label": account.identity_label,
            "session_status": account.session_status,
            "last_verified_at": account.last_verified_at.isoformat()
            if account.last_verified_at
            else None,
        }

    async def verify_account_session(self, account_id: str) -> dict[str, Any]:
        cleaned_id = self._validate_account_id(account_id)
        session = self.store.read(cleaned_id)
        if session is None:
            now = utc_now()
            account = self.repo.upsert_account(
                cleaned_id,
                session_status="missing",
                last_verified_at=now,
                update_last_verified=True,
            )
            return {
                "account_id": account.id,
                "session_status": "missing",
                "identity_label": account.identity_label,
                "message": "未找到本地 session 文件",
                "last_verified_at": now.isoformat(),
            }

        creds = self.credentials_service.get_credentials()
        with self._acquire_account_lock_nonblocking(cleaned_id):
            now = utc_now()
            try:
                parsed_session = self._session_parser(session)
            except Exception:
                return {
                    "account_id": cleaned_id,
                    "session_status": "invalid",
                    "identity_label": "",
                    "message": "本地 session 文件格式无效，请重新登录或导入",
                    "last_verified_at": now.isoformat(),
                }
            client = self._client_factory(parsed_session, creds.api_id, creds.api_hash)
            try:
                await client.connect()
                if not await client.is_user_authorized():
                    account = self.repo.upsert_account(
                        cleaned_id,
                        session_status="invalid",
                        last_verified_at=now,
                        update_last_verified=True,
                    )
                    return {
                        "account_id": account.id,
                        "session_status": "invalid",
                        "identity_label": account.identity_label,
                        "message": "会话未授权或已在 Telegram 端被终止",
                        "last_verified_at": now.isoformat(),
                    }
                identity = format_telegram_identity(await client.get_me())
                account = self.repo.upsert_account(
                    cleaned_id,
                    identity_label=identity,
                    session_status="ready",
                    last_verified_at=now,
                    update_last_verified=True,
                )
                return {
                    "account_id": account.id,
                    "session_status": "ready",
                    "identity_label": identity,
                    "message": "会话有效，连接正常",
                    "last_verified_at": now.isoformat(),
                }
            except AuthError as exc:
                return {
                    "account_id": cleaned_id,
                    "session_status": "invalid",
                    "identity_label": "",
                    "message": str(exc),
                    "last_verified_at": now.isoformat(),
                }
            except Exception as exc:
                return {
                    "account_id": cleaned_id,
                    "session_status": "invalid",
                    "identity_label": "",
                    "message": f"连通性测试失败: {type(exc).__name__}",
                    "last_verified_at": now.isoformat(),
                }
            finally:
                await _safe_disconnect(client)

    async def test_api_credentials(
        self,
        *,
        api_id: int | None = None,
        api_hash: str | None = None,
    ) -> dict[str, Any]:
        if api_id is not None or api_hash is not None:
            if api_id is None or api_id <= 0:
                raise AuthError("TELEGRAM_API_ID 必须是正整数")
            cleaned_hash = (api_hash or "").strip()
            if not cleaned_hash:
                raise AuthError("TELEGRAM_API_HASH 不能为空")
            register_secrets((cleaned_hash,))
            target_id, target_hash = api_id, cleaned_hash
        else:
            creds = self.credentials_service.get_credentials()
            target_id, target_hash = creds.api_id, creds.api_hash

        client = self._client_factory(StringSession(), target_id, target_hash)
        try:
            await client.connect()
            return {"reachable": True, "message": "Telegram DC 握手成功"}
        except Exception as exc:
            return {"reachable": False, "message": f"连接 Telegram 失败: {type(exc).__name__}"}
        finally:
            await _safe_disconnect(client)

    async def test_workflow_target(self, *, account_id: str, target: str) -> dict[str, Any]:
        cleaned_id = self._validate_account_id(account_id)
        cleaned_target = target.strip()
        if not cleaned_target:
            raise AuthError("目标 Bot 不能为空")
        session = self.store.read(cleaned_id)
        if session is None:
            raise AuthError(f"账号 {cleaned_id!r} 尚无可用会话，请先完成登录或导入")
        creds = self.credentials_service.get_credentials()

        with self._acquire_account_lock_nonblocking(cleaned_id):
            try:
                parsed_session = self._session_parser(session)
            except Exception as exc:
                raise AuthError(f"账号 {cleaned_id!r} 的 session 文件格式无效") from exc
            client: Any = self._client_factory(parsed_session, creds.api_id, creds.api_hash)
            try:
                await client.connect()
                if not await client.is_user_authorized():
                    raise AuthError(f"账号 {cleaned_id!r} 会话已失效，请重新认证")
                entity = await client.get_entity(cleaned_target)
                entity_type = type(entity).__name__
                username = getattr(entity, "username", None)
                title = getattr(entity, "title", None) or getattr(entity, "first_name", None)
                label = (
                    f"@{username}" if isinstance(username, str) and username else str(title or "")
                )
                return {
                    "reachable": True,
                    "target": cleaned_target,
                    "entity_type": entity_type,
                    "display_label": label,
                    "message": "目标可达（未发送任何消息）",
                }
            except AuthError:
                raise
            except Exception as exc:
                return {
                    "reachable": False,
                    "target": cleaned_target,
                    "entity_type": None,
                    "display_label": "",
                    "message": f"无法解析目标: {type(exc).__name__}",
                }
            finally:
                await _safe_disconnect(client)

    async def _require_flow(self, flow_id: str, *, expected_stage: str) -> _AuthFlowState:
        flow = self._flows.get(flow_id)
        if flow is None or monotonic() > flow.expires_at:
            if flow is not None:
                self._flows.pop(flow_id, None)
                await _safe_disconnect(flow.client)
            raise AuthFlowNotFoundError("认证会话不存在或已过期，请重新发起")
        if flow.stage != expected_stage:
            raise AuthFlowConflictError(f"当前认证步骤不匹配（期望 {expected_stage}）")
        return flow

    async def _finalize_flow(self, flow: _AuthFlowState) -> dict[str, Any]:
        self._flows.pop(flow.flow_id, None)
        try:
            if not await flow.client.is_user_authorized():
                raise AuthError("Telegram 未完成该账号授权")
            identity = format_telegram_identity(await flow.client.get_me())
            session = flow.client.session.save()
            if not isinstance(session, str) or not session:
                raise AuthError("Telegram 返回了空的会话")
            with self._acquire_account_lock_nonblocking(flow.account_id):
                self.store.write(flow.account_id, session)
                now = utc_now()
                account = self.repo.upsert_account(
                    flow.account_id,
                    display_name=flow.display_name,
                    identity_label=identity,
                    session_status="ready",
                    last_verified_at=now,
                    update_last_verified=True,
                )
            return {
                "flow_id": flow.flow_id,
                "account_id": account.id,
                "stage": "completed",
                "identity_label": account.identity_label,
                "session_status": account.session_status,
            }
        finally:
            await _safe_disconnect(flow.client)

    async def _cleanup_loop(self) -> None:
        while True:
            await asyncio.sleep(CLEANUP_INTERVAL_SECONDS)
            now = monotonic()
            expired_ids = [fid for fid, flow in self._flows.items() if now > flow.expires_at]
            for fid in expired_ids:
                await self.cancel_flow(fid)


async def _safe_disconnect(client: Any) -> None:
    with contextlib.suppress(Exception):
        await client.disconnect()
