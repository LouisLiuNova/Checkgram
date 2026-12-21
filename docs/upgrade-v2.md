# Checkgram v1.0.1 → v2.0.0 升级与回滚手册

本文说明如何从纯 CLI 的 `v1.0.1` 平滑升级到基于 Web 面板与自动 HTTPS 的 `v2.0.0`，并保留完整回滚路径。

## 升级前准备与备份

1. 记录当前运行的镜像版本（如 `v1.0.1`）。
2. 备份现有 `config.toml`、`.env`、`compose.yaml` 与 `checkgram-data` 卷：

   ```bash
   mkdir -p ./backups
   cp config.toml .env compose.yaml ./backups/
   docker run --rm \
     -v checkgram_checkgram-data:/data:ro \
     -v "$PWD/backups:/backup" \
     alpine tar czf /backup/checkgram-data-v1.tar.gz -C /data .
   chmod 600 ./backups/*
   ```

3. 确认域名 DNS 已解析到目标 VPS，且公网防火墙放行 TCP `80` / `443`（如使用 Caddy 自动 HTTPS，建议同时放行 UDP `443` 以支持 HTTP/3）。

## 升级步骤

1. 拉取 v2.0 源码文件（确保包含新的 `compose.yaml`、`compose.caddy.yaml`、`Caddyfile`）。
2. 在 `.env` 中补充：

   ```dotenv
   CHECKGRAM_DOMAIN=checkgram.example.com
   ACME_EMAIL=admin@example.com
   CHECKGRAM_SETUP_TOKEN=请替换为一次性高熵口令
   ```

   原有 `TELEGRAM_API_ID` / `TELEGRAM_API_HASH` 可继续保留作为默认回退，也可后续在 Web 面板中加密接管。

3. 如需保留旧版 `config.toml` 供 `/setup` 向导一键导入，可临时在 `compose.yaml` 的 `checkgram.volumes` 中挂载 `./config.toml:/app/config.toml:ro`（导入完成后即可移除挂载）。
   - 该挂载仅用于在 `/setup` 页面展示「导入现有配置文件中的工作流」勾选框，由你决定是否导入；
   - 若直接通过命令行 `checkgram web --import-config <path>` 启动，则会在数据库暂无工作流时静默自动导入。
4. 启动 v2.0 服务：

   ```bash
   CHECKGRAM_IMAGE_TAG=v2.0.0 docker compose -f compose.yaml -f compose.caddy.yaml pull
   CHECKGRAM_IMAGE_TAG=v2.0.0 docker compose -f compose.yaml -f compose.caddy.yaml up -d --no-build
   ```

5. 浏览器打开 `https://<你的域名>`：
   - 首次访问进入 `/setup`，输入 `CHECKGRAM_SETUP_TOKEN`，创建管理员账号密码；
   - 如挂载了旧 `config.toml`，勾选「导入现有配置文件中的工作流」即可一键迁移；
   - 启动时后端会自动扫描 `/data/*.session` 并注册到 **Telegram 账号** 页，建议在面板点击「测试连通性」核验每个账号状态；
   - 建议在 **系统设置** 中立即开启两步验证并保存恢复码。

## 兼容性说明

- v2.0 会话文件仍保持为 `/data/<account_id>.session`（格式与 `v1.0.1` 完全一致），不破坏原有 CLI 会话。
- 新增文件均位于 `/data` 内：`checkgram.db`（WAL）、`.master.key`（仅在未设置 `CHECKGRAM_SECRET_KEY` 时生成）。
- 建议升级后定期备份整个 `checkgram-data` 卷，并妥善保存 `CHECKGRAM_SECRET_KEY`（如已显式设置）。

## 回滚到 v1.0.1

如需回退至 `v1.0.1`：

1. 停止 v2.0 服务（不要加 `-v`，避免删除卷）：

   ```bash
   docker compose -f compose.yaml -f compose.caddy.yaml down
   ```

2. 恢复备份的 `compose.yaml`、`config.toml` 与 `.env`。
3. 如希望彻底恢复升级前卷状态，可使用备份归档恢复 `checkgram_checkgram-data`；或者直接保留原 `*.session` 文件，用 `v1.0.1` 镜像启动：

   ```bash
   CHECKGRAM_IMAGE_TAG=v1.0.1 docker compose up -d --no-build --pull never
   docker compose run --rm checkgram validate --data-dir /data
   ```

4. 确认容器健康运行、会话校验通过且无异常报错。
