# Checkgram 开发指南

本文档面向项目贡献者与本地开发者，说明 v2.1.0 的代码分层、环境变量、CLI 参数、API 路由概览及与 CI 对齐的验证命令。

- 用户与配置指南：[TOML 配置参考](configuration.md)、[v2.0 升级与回滚手册](upgrade-v2.md)
- 前端专题说明：[web/README.md](../web/README.md)

## 架构与目录分层

### 后端（`checkgram/`）

| 模块 / 目录 | 职责 |
| --- | --- |
| `checkgram/cli.py` | 统一命令行入口，提供 `web`、`validate`、`auth`、`run`、`serve` 子命令 |
| `checkgram/config.py` / `config_codec.py` | TOML 配置解析校验模型与字典/TOML 双向编解码 |
| `checkgram/workflow.py` / `runtime.py` | 工作流状态机执行引擎、按钮安全约束、单轮 1 小时预算与事件观察钩子 |
| `checkgram/scheduler.py` | 严格未来调度计算、2/4/8/16 分钟退避与时间排序 |
| `checkgram/auth.py` / `telegram.py` | 独立 `StringSession` 存储、权限控制（`0600`）与 Telethon 交互封装 |
| `checkgram/locks.py` / `logging.py` / `errors.py` | 服务锁、账号锁、Loguru 脱敏日志与异常定义 |
| `checkgram/db/` | SQLModel + SQLite（WAL 模式、外键开启、`0600` 权限）表模型、引擎初始化与仓库层 |
| `checkgram/security/` | Argon2id 密码哈希、会话/恢复码、TOTP 2FA、一次性初始化口令、Fernet 加密（`SecretBox`）、安全响应头/CSRF/Origin 中间件与可信代理滑动窗口限流 |
| `checkgram/service/` | 凭据统一解析（`credentials.py`）、内存事件总线（`event_bus.py`）、热重载串行调度服务（`scheduler_service.py`）与 Web 端 Telegram 登录/验活/目标探测管理器（`telegram_auth.py`） |
| `checkgram/web/` | FastAPI 应用工厂（`app.py`）、依赖注入与序列化（`deps.py`、`schemas.py`）、REST/SSE 路由（`routes/`）及静态 SPA 托管 |

### 前端（`web/`）

采用 Nuxt 4 静态 SPA 模式（`ssr: false`），通过 `@vite-pwa/nuxt` 生成 PWA 壳资源；生产环境由三阶段 `Dockerfile` 构建至 `/app/web-dist` 并由 `checkgram web --static-dir /app/web-dist` 单进程托管。目录详情见 [web/README.md](../web/README.md)。

## 环境变量完整清单

| 变量名 | 默认值 | 作用域 | 说明 |
| --- | --- | --- | --- |
| `CHECKGRAM_DOMAIN` | 无（启用 Caddy 时必填） | `compose.caddy.yaml` / `Caddyfile` | 公网访问域名，用于自动申请 HTTPS 证书并注入 `CHECKGRAM_PUBLIC_URL` |
| `ACME_EMAIL` | 无（启用 Caddy 时必填） | `compose.caddy.yaml` / `Caddyfile` | Let's Encrypt 证书通知邮箱 |
| `CHECKGRAM_IMAGE_TAG` | `local` | `compose.yaml` | 容器镜像标签；生产部署建议固定 GHCR Release Tag（如 `v2.1.0`） |
| `CHECKGRAM_PORT` | `58080` | `compose.yaml` | 宿主机仅绑定 `127.0.0.1` 的映射端口 |
| `CHECKGRAM_SECRET_KEY` | 自动生成 `/data/.master.key` | 后端 `SecretBox` | 数据库敏感字段（`api_hash`、TOTP 密钥等）Fernet 加密主密钥；留空则在 `--data-dir` 自动创建 `0600` 密钥文件 |
| `CHECKGRAM_SETUP_TOKEN` | 随机生成并打印至日志 | 后端 `SetupTokenManager` | 首次访问 `/setup` 初始化管理员时要求的一次性口令 |
| `CHECKGRAM_ADMIN_USERNAME` | `admin` | 后端 `WebAppConfig` | 与 `CHECKGRAM_ADMIN_PASSWORD` 配合使用，仅在尚未初始化管理员时生效 |
| `CHECKGRAM_ADMIN_PASSWORD` | 空 | 后端 `WebAppConfig` | 若设置且尚无管理员，启动时静默创建初始管理员并清除初始化口令 |
| `CHECKGRAM_PUBLIC_URL` | 空 | 后端 `WebAppConfig` | 公网基础 URL（如 `https://checkgram.example.com`）；用于 HTTPS Cookie `Secure` 判定及 Origin 校验 |
| `CHECKGRAM_BEHIND_PROXY` | `false` | 后端 `WebAppConfig` | 取值为 `1`/`true`/`yes`/`on` 时视为位于反向代理后；未显式设置 `CHECKGRAM_TRUSTED_PROXIES` 时信任回环及 Docker 私网段 |
| `CHECKGRAM_TRUSTED_PROXIES` | 见右侧说明 | 后端 `parse_trusted_proxies` | 逗号分隔的 CIDR 列表。留空时：`CHECKGRAM_BEHIND_PROXY=false` 仅信任 `127.0.0.1/32,::1/128`；为 `true` 时信任回环与 `10.0.0.0/8,172.16.0.0/12,192.168.0.0/16` |
| `TELEGRAM_API_ID` | 空 | CLI 必填 / Web 回退 | Telegram 应用 `api_id`（正整数）；Web 模式下数据库加密配置优先于环境变量 |
| `TELEGRAM_API_HASH` | 空 | CLI 必填 / Web 回退 | Telegram 应用 `api_hash`；不会输出到日志或回显到前端 |
| `NUXT_API_PROXY_TARGET` | `http://127.0.0.1:54321` | 前端开发代理 | `bun run dev` 时将 `/api` 代理到的后端地址 |
| `NUXT_TELEMETRY_DISABLED` | 未设置 | 前端构建 / CI | 设为 `1` 可禁用 Nuxt 遥测交互提示，避免非 TTY 环境中阻塞 |

## CLI 参数参考

| 命令 | 参数 | 默认值 / 说明 |
| --- | --- | --- |
| `checkgram web` | `--host` | `0.0.0.0` |
|  | `--port` | `8080` |
|  | `--data-dir` | `/data`（存放 `checkgram.db`、`.master.key`、`*.session` 与锁文件） |
|  | `--static-dir` | `None`；指定前端静态产物目录（如 `/app/web-dist` 或 `web/.output/public`）时启用 SPA 托管 |
|  | `--import-config` | `None`；显式指定时会在数据库暂无工作流的情况下**启动静默导入**该 TOML 文件 |
| `checkgram validate` | `--config` / `--data-dir` | `--config` 默认 `config.toml`；传入 `--data-dir` 时同时校验所引用账号 session 是否存在 |
| `checkgram auth ACCOUNT_ID` | `--data-dir` | 默认 `/data`；终端交互认证单个账号 |
| `checkgram run WORKFLOW_ID` | `--config` / `--data-dir` | 立即执行一个 TOML 工作流 |
| `checkgram serve` | `--config` / `--data-dir` | 无 Web 界面的纯定时调度器 |

> **配置导入行为差异**：Docker 镜像未传入 `--import-config`，而是自动探测 `/app/config.toml` 是否存在（`WebAppConfig.from_env`）；若存在，则仅在 `/setup` 页面展示「导入现有配置文件中的工作流」勾选框供用户确认导入。而通过 CLI 参数 `--import-config <path>` 启动时，会设置 `auto_import_config=True`，在数据库无工作流时启动阶段自动导入。

## HTTP / SSE API 概览

生产 FastAPI 实例默认关闭 `/docs`、`/redoc` 与 `/openapi.json`（见 `checkgram/web/app.py`）。

- **鉴权与安全机制**：
  - 登录后通过 `HttpOnly` Cookie（`checkgram_session`，`SameSite=Lax`，HTTPS 下标记 `Secure`）维持会话；
  - 所有已登录状态变更请求（`POST` / `PUT` / `PATCH` / `DELETE`）必须携带与当前会话匹配的 `X-CSRF-Token` 请求头；当设置 `CHECKGRAM_PUBLIC_URL` 且请求携带 `Origin` 时同步校验来源一致；
  - 认证、初始化、敏感凭据等接口均受响应安全头（CSP、`nosniff`、`DENY`）与滑动窗口限流保护。

| 模块前缀 | 方法与路径 | 说明 |
| --- | --- | --- |
| `/api/v1` | `GET /health` | 公开健康探针 |
| `/api/v1/setup` | `GET /status`、`POST /initialize` | 查询初始化状态、校验初始化口令并创建管理员 |
| `/api/v1/auth` | `POST /login`、`POST /login/totp`、`POST /logout`、`GET /me` | 密码登录、TOTP/恢复码验证、登出与当前会话信息 |
| `/api/v1/dashboard` | `GET /overview` | 总览统计（`range=today\|7d\|14d\|30d` 或自定义 `start_date`/`end_date`，最长 180 天） |
| `/api/v1` | `GET /workflows`、`GET /workflows/{workflow_id}`、`POST /workflows`、`PUT /workflows/{workflow_id}`、`PATCH /workflows/{workflow_id}/toggle`、`DELETE /workflows/{workflow_id}`、`POST /workflows/{workflow_id}/run` | 工作流 CRUD、启停切换与即时触发（排队返回 `202`） |
| `/api/v1` | `POST /workflows/validate`、`POST /workflows/test-target` | 离线校验工作流结构；在不发消息前提下探测目标 Bot 可达性 |
| `/api/v1` | `POST /config/import-toml`、`GET /config/export-toml` | TOML 配置双向导入导出 |
| `/api/v1/runs` | `GET ""`、`GET /{run_id}`、`POST /{run_id}/cancel` | 执行历史筛选分页、脱敏步骤事件明细与取消排队中的手动任务 |
| `/api/v1/accounts` | `GET ""`、`POST /auth/start`、`POST /auth/{flow_id}/verify-code`、`POST /auth/{flow_id}/verify-password`、`DELETE /auth/{flow_id}`、`POST /import-session`、`POST /{account_id}/verify`、`DELETE /{account_id}` | 账号列表、Web 分步登录流程、`StringSession` 导入验活、连通性检测与删除 |
| `/api/v1/settings` | `GET ""`、`PUT ""`、`GET /telegram-api`、`PUT /telegram-api`、`DELETE /telegram-api`、`POST /telegram-api/test` | 全局运行设置（时区、超时、保留策略）与加密 Telegram API 凭据管理/连接测试 |
| `/api/v1/security` | `POST /password`、`POST /totp/setup`、`POST /totp/enable`、`POST /totp/disable`、`GET /sessions`、`DELETE /sessions/{session_id}`、`DELETE /sessions` | 修改管理员密码、TOTP 两步验证配置与活跃会话管理/吊销 |
| `/api/v1/events` | `GET /stream` | SSE 实时事件流（支持 `?once=true` 读取单帧快照；默认每 15 秒发送 `: ping` 心跳） |

## 本地联调与 CI 对齐验证

### 双服务热重载（推荐开发方式）

默认示例使用 `50000~60000` 端口区间：

```bash
# 终端 1：后端
uv sync --locked --dev
CHECKGRAM_SETUP_TOKEN=dev-token uv run checkgram web \
  --host 127.0.0.1 \
  --port 54321 \
  --data-dir ./data

# 终端 2：前端
cd web
bun install --frozen-lockfile
NUXT_API_PROXY_TARGET=http://127.0.0.1:54321 bun run dev --host 127.0.0.1 --port 54322
```

访问 `http://127.0.0.1:54322`。如需在启动时把示例 `config.toml` 静默导入空数据库，可在后端命令中追加 `--import-config config.toml`。

### 单进程静态托管联调

```bash
cd web && NUXT_TELEMETRY_DISABLED=1 bun run generate && cd ..
CHECKGRAM_SETUP_TOKEN=dev-token uv run checkgram web \
  --host 127.0.0.1 \
  --port 54325 \
  --data-dir ./data \
  --static-dir web/.output/public
```

### 质量检查与构建（与 `.github/workflows/ci.yml` 一致）

```bash
# 后端
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest

# 前端
cd web
NUXT_TELEMETRY_DISABLED=1 bunx nuxt prepare
bun run test
bun run typecheck
NUXT_TELEMETRY_DISABLED=1 bun run generate
test -f .output/public/index.html
test -f .output/public/manifest.webmanifest
test -f .output/public/sw.js
bun run verify:pwa

# 容器、Compose 与 Caddyfile
cd ..
docker build --tag checkgram:ci .
docker compose -f compose.yaml config --quiet
CHECKGRAM_DOMAIN=example.com ACME_EMAIL=admin@example.com docker compose -f compose.yaml -f compose.caddy.yaml config --quiet
docker run --rm \
  -e CHECKGRAM_DOMAIN=example.com \
  -e ACME_EMAIL=admin@example.com \
  -v "$PWD/Caddyfile:/etc/caddy/Caddyfile:ro" \
  caddy:2-alpine caddy validate --config /etc/caddy/Caddyfile
```
