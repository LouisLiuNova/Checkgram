# Checkgram

Checkgram 是一个可公网自托管的 Telegram 定时工作流服务，提供基于 Web 面板（支持 PWA 安装、亮/暗模式切换）的可视化配置、实时状态监控与账号连接管理，无需日常 SSH 登录后台修改配置文件。

## 核心能力

- **免 SSH 可视化运维**：在浏览器中完成 Telegram 应用凭据登记与连接测试、账号分步登录（手机号 → 验证码 → 2FA）或已有 `StringSession` 导入验活、工作流编排与流程图预览、启停开关、即时试跑及配置导入导出；保存即热生效，无需重启容器。
- **公网自托管安全**：首次初始化支持一次性口令防抢注；单管理员 Argon2id 密码哈希、服务端可吊销 `HttpOnly` Cookie 会话、CSRF/Origin 防护、登录滑动窗口限流、可选 TOTP 两步验证（含单次恢复码）；敏感凭据使用 Fernet 静态加密存储。
- **总览与执行历史**：提供时间范围切换、运行成功率与下一次触发倒计时、平滑趋势曲线图、工作流结果/步骤诊断环形统计（支持下钻筛选）、近期记录、稳定性排行、未来 24 小时串行触发队列及实时脱敏步骤日志抽屉。
- **开箱即用 HTTPS**：内置环境变量驱动的 `Caddyfile` 与 `compose.caddy.yaml`，自动申请和续期 Let's Encrypt 证书，并为实时事件流禁用压缩缓冲。
- **轻量化与向下兼容**：Nuxt 4 静态产物与 FastAPI 后端、热重载串行调度器打包为单一容器，数据与会话统一持久化在 `/data`；完整保留原有 `validate`、`auth`、`run`、`serve` CLI 命令与 `config.toml` 双向导入导出。

## 快速开始（公网 HTTPS 一键部署）

准备一台有公网 IP 的 VPS、将域名 A/AAAA 记录指向该服务器，并安装 Docker 与 Docker Compose。

1. **配置 `.env`**：

   ```bash
   cp .env.example .env
   ```

   取消注释并填写：

   ```dotenv
   CHECKGRAM_DOMAIN=checkgram.example.com
   ACME_EMAIL=admin@example.com
   # 可选：预设首次初始化口令（不填则启动后从容器日志查看一次性口令）
   # CHECKGRAM_SETUP_TOKEN=your_setup_token
   ```

2. **启动服务**：

   ```bash
   docker compose -f compose.yaml -f compose.caddy.yaml up -d
   ```

   如果尚未预设 `CHECKGRAM_SETUP_TOKEN`，查看一次性初始化口令：

   ```bash
   docker compose logs checkgram | grep "Checkgram Setup"
   ```

3. **浏览器完成配置**：

   打开 `https://checkgram.example.com` → 在 `/setup` 初始化管理员账号并选择默认时区 → 前往 **Telegram 账号** 配置应用凭据并添加账号 → 前往 **工作流** 创建或导入定时任务。

> 若服务器已有 Nginx / Cloudflare Tunnel 等反向代理，仅需执行 `docker compose up -d`，并将反代指向 `http://127.0.0.1:58080`（可通过 `CHECKGRAM_PORT` 修改），同时设置 `CHECKGRAM_BEHIND_PROXY=true` 与 `CHECKGRAM_PUBLIC_URL=https://你的域名`。

## 从 v1.0.1 升级

v1.0.1 → v2.0.0 升级前务必备份原 `config.toml`、`.env` 与 `checkgram-data` 卷，详见 [v2.0 升级与回滚手册](docs/upgrade-v2.md)。

## 本地开发（双服务热重载）

需要 Python 3.13 + [uv](https://docs.astral.sh/uv/) 和 [Bun](https://bun.com/docs)。默认示例使用 `50000~60000` 区间端口：

```bash
# 1. 启动后端（终端 1）
uv sync --locked --dev
CHECKGRAM_SETUP_TOKEN=dev-token uv run checkgram web \
  --host 127.0.0.1 \
  --port 54321 \
  --data-dir ./data \
  --import-config config.toml

# 2. 启动前端（终端 2）
cd web
bun install --frozen-lockfile
NUXT_API_PROXY_TARGET=http://127.0.0.1:54321 bun run dev --host 127.0.0.1 --port 54322
```

访问 `http://127.0.0.1:54322` 进行联调。

### 质量检查与构建

```bash
# 后端
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest

# 前端
cd web
bun run typecheck
bun run generate

# 容器与配置
docker build --tag checkgram:v2 .
docker compose -f compose.yaml config --quiet
CHECKGRAM_DOMAIN=example.com ACME_EMAIL=admin@example.com docker compose -f compose.yaml -f compose.caddy.yaml config --quiet
```

## 原生 CLI 命令（兼容保留）

除默认启动 Web 面板的 `checkgram web` 外，所有 v1 CLI 子命令均继续保留：

| 命令 | 用途 |
| --- | --- |
| `web` | 启动 Web 控制台、REST/SSE API 与热重载串行调度器 |
| `validate` | 仅读取 TOML 并离线校验，不连接 Telegram |
| `auth ACCOUNT_ID` | 终端交互认证单个本地账号并保存独立 StringSession |
| `run WORKFLOW_ID` | 立即执行一个 TOML 工作流 |
| `serve` | 无 Web 界面的纯定时调度器 |

## 安全与日志

- 每个 Telegram 账号使用独立 `/data/<account_id>.session` 文件（权限 `0600`），SQLite 位于 `/data/checkgram.db`（权限 `0600`），字段加密主密钥位于 `/data/.master.key`（权限 `0600`）；
- `api_hash`、StringSession、手机号、验证码、2FA 密码、TOTP 密钥、callback data 和完整回复正文不会进入日志或回显到前端；
- PWA Service Worker 仅缓存静态壳资源，明确排除 `/api/*` 与 SSE 实时流，确保认证与业务数据始终实时走网络；
- 生产容器以非 root 用户（`10001:10001`）运行、根文件系统只读、清空全部 Linux capabilities 并禁止提权，内存上限默认 `384m`；
- 请勿提交 `.env`、`data/`、`*.db*`、`.master.key` 与 `*.session` 文件。

## 许可证

项目使用 [GPL-3.0](LICENSE)。
