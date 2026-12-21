"""FastAPI application factory, lifecycle management, and static SPA hosting."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from telethon import TelegramClient
from telethon.sessions import StringSession

from ..auth import ClientFactory, SessionParser, SessionStore
from ..config import load_config
from ..config_codec import workflow_config_to_dict
from ..db import DatabaseRepository, create_db_engine, init_db
from ..errors import ConfigError
from ..locks import ServiceLock
from ..logging import configure_logging
from ..security import (
    SecretBox,
    SecurityHeadersMiddleware,
    SetupTokenManager,
    SlidingWindowRateLimiter,
    TotpChallengeStore,
    hash_password,
    parse_trusted_proxies,
)
from ..service import CredentialsService, EventBus, RoundRunnerFunc, SchedulerService
from ..service.telegram_auth import TelegramAuthManager
from .deps import AppState
from .routes import (
    accounts,
    auth,
    dashboard,
    events,
    health,
    runs,
    security,
    settings,
    setup,
    workflows,
)


@dataclass(slots=True)
class WebAppConfig:
    data_dir: Path
    static_dir: Path | None = None
    legacy_config_path: Path | None = None
    auto_import_config: bool = False
    public_url: str = ""
    behind_proxy: bool = False
    trusted_proxies_raw: str = ""
    setup_token: str | None = None
    bootstrap_admin_username: str = "admin"
    bootstrap_admin_password: str | None = None
    enable_service_lock: bool = True
    enable_scheduler: bool = True
    login_rate_limit: int = 10
    login_rate_window_seconds: float = 300.0
    client_factory: ClientFactory = TelegramClient
    session_parser: SessionParser = StringSession
    round_runner: RoundRunnerFunc | None = None

    @classmethod
    def from_env(
        cls,
        *,
        data_dir: Path,
        static_dir: Path | None = None,
        legacy_config_path: Path | None = None,
        auto_import_config: bool = False,
    ) -> WebAppConfig:
        behind_proxy_raw = os.environ.get("CHECKGRAM_BEHIND_PROXY", "").strip().lower()
        behind_proxy = behind_proxy_raw in {"1", "true", "yes", "on"}
        default_legacy = legacy_config_path
        if default_legacy is None:
            candidate = Path("/app/config.toml")
            if candidate.is_file():
                default_legacy = candidate
        return cls(
            data_dir=data_dir,
            static_dir=static_dir,
            legacy_config_path=default_legacy,
            auto_import_config=auto_import_config,
            public_url=os.environ.get("CHECKGRAM_PUBLIC_URL", "").strip(),
            behind_proxy=behind_proxy,
            trusted_proxies_raw=os.environ.get("CHECKGRAM_TRUSTED_PROXIES", "").strip(),
            setup_token=os.environ.get("CHECKGRAM_SETUP_TOKEN"),
            bootstrap_admin_username=(
                os.environ.get("CHECKGRAM_ADMIN_USERNAME", "admin").strip() or "admin"
            ),
            bootstrap_admin_password=os.environ.get("CHECKGRAM_ADMIN_PASSWORD"),
        )


def _maybe_bootstrap_admin(state: AppState, config: WebAppConfig) -> None:
    if state.repo.has_admin():
        state.setup_tokens.clear()
        return
    if config.bootstrap_admin_password:
        pw_hash = hash_password(config.bootstrap_admin_password)
        state.repo.create_admin(config.bootstrap_admin_username, pw_hash)
        state.setup_tokens.clear()
        return
    banner_token = state.setup_tokens.token_for_banner
    if banner_token:
        print(
            "[Checkgram Setup] 尚未初始化管理员账户。首次访问 /setup 请输入一次性初始化口令："
            f" {banner_token}",
            flush=True,
        )


def _maybe_import_initial_config(repo: DatabaseRepository, config_path: Path | None) -> None:
    if config_path is None or not config_path.is_file():
        return
    if repo.list_workflows():
        return
    try:
        parsed = load_config(config_path)
    except (ConfigError, OSError):
        return
    repo.replace_all_workflows(
        [workflow_config_to_dict(wf) for wf in parsed.workflows],
        timezone=parsed.app.timezone,
        step_timeout=parsed.app.step_timeout,
    )


def _mount_static_spa(app: FastAPI, static_dir: Path | None) -> None:
    if static_dir is None or not (static_dir / "index.html").is_file():
        return
    resolved_root = static_dir.resolve()
    index_file = resolved_root / "index.html"

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        if full_path:
            candidate = (resolved_root / full_path).resolve()
            if candidate.is_relative_to(resolved_root) and candidate.is_file():
                return FileResponse(candidate)
            nested_index = (resolved_root / full_path / "index.html").resolve()
            if nested_index.is_relative_to(resolved_root) and nested_index.is_file():
                return FileResponse(nested_index)
        return FileResponse(index_file)


def create_app(config: WebAppConfig) -> FastAPI:
    """Build a configured Checkgram FastAPI application instance."""
    configure_logging()
    engine = create_db_engine(config.data_dir)
    init_db(engine)
    repo = DatabaseRepository(engine)
    secret_box = SecretBox.from_env_or_data_dir(config.data_dir)
    setup_tokens = SetupTokenManager(configured_token=config.setup_token)
    credentials_service = CredentialsService(repo, secret_box)
    event_bus = EventBus()
    scheduler = SchedulerService(
        repo=repo,
        credentials_service=credentials_service,
        event_bus=event_bus,
        data_dir=config.data_dir,
        round_runner=config.round_runner,
        client_factory=config.client_factory,
    )
    telegram_auth = TelegramAuthManager(
        repo=repo,
        credentials_service=credentials_service,
        data_dir=config.data_dir,
        client_factory=config.client_factory,
        session_parser=config.session_parser,
    )
    state = AppState(
        data_dir=config.data_dir,
        static_dir=config.static_dir,
        legacy_config_path=config.legacy_config_path,
        public_url=config.public_url,
        trusted_proxies=parse_trusted_proxies(
            config.trusted_proxies_raw, behind_proxy=config.behind_proxy
        ),
        repo=repo,
        secret_box=secret_box,
        setup_tokens=setup_tokens,
        challenge_store=TotpChallengeStore(),
        login_limiter=SlidingWindowRateLimiter(
            max_attempts=config.login_rate_limit,
            window_seconds=config.login_rate_window_seconds,
        ),
        auth_limiter=SlidingWindowRateLimiter(
            max_attempts=config.login_rate_limit,
            window_seconds=config.login_rate_window_seconds,
        ),
        credentials_service=credentials_service,
        event_bus=event_bus,
        scheduler=scheduler,
        telegram_auth=telegram_auth,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        service_lock: ServiceLock | None = None
        if config.enable_service_lock:
            service_lock = ServiceLock(config.data_dir)
            service_lock.__enter__()
        try:
            state.repo.recover_interrupted_runs()
            state.repo.sync_existing_sessions(SessionStore(config.data_dir))
            if config.auto_import_config and config.legacy_config_path is not None:
                _maybe_import_initial_config(state.repo, config.legacy_config_path)
            _maybe_bootstrap_admin(state, config)
            state.telegram_auth.start_cleanup_loop()
            if config.enable_scheduler:
                state.scheduler.start()
            yield
        finally:
            await state.scheduler.stop()
            await state.telegram_auth.stop()
            if service_lock is not None:
                service_lock.__exit__(None, None, None)

    app = FastAPI(
        title="Checkgram API",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.checkgram = state
    app.add_middleware(SecurityHeadersMiddleware)

    app.include_router(health.router)
    app.include_router(setup.router)
    app.include_router(auth.router)
    app.include_router(dashboard.router)
    app.include_router(workflows.router)
    app.include_router(runs.router)
    app.include_router(accounts.router)
    app.include_router(settings.router)
    app.include_router(security.router)
    app.include_router(events.router)

    _mount_static_spa(app, config.static_dir)
    return app
