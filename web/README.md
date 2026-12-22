# Checkgram Web 面板前端

本目录是 Checkgram v2.0.0 的 Web 控制台前端，基于 **Nuxt 4** + **Vue 3** + **TypeScript** + **shadcn-vue** + **Tailwind CSS 4** + **@unovis/vue** + **@vue-flow/core**（含 `background`、`controls`、`minimap`）+ **elkjs** + **@vite-pwa/nuxt** 构建，使用 **Vitest** 进行前端单元测试，支持亮/暗/跟随系统模式、PWA 安装与移动端自适应。包管理器统一使用 **[Bun](https://bun.com/docs)**。

## 目录结构

| 路径 | 用途 |
| --- | --- |
| `app/pages/` | 页面路由：总览（`/`）、工作流（`/workflows`、`new`、`[id]`）、执行历史（`/runs`）、Telegram 账号（`/accounts`）、系统设置（`/settings`）、登录（`/login`）、初始化（`/setup`）及错误页 |
| `app/components/` | 业务组件（`dashboard/`、`workflows/`、`runs/`、`accounts/`、`security/`、`layout/`、`base/`）与 `ui/` 基础组件；其中 `workflows/` 包含模板选择（`TemplatePicker`）、加号插入（`InsertStepDivider`）、跳转选择器（`TargetSelect`）、分支行（`CaseRow`）、句子式步骤卡（`StepCard`）及 `graph/` 流程图自定义节点与边 |
| `app/composables/` | API 封装（`useApi`）、认证状态（`useAuth`）、SSE 实时流（`useEventStream`）、流程图构建与布局持久化（`useWorkflowGraph`）、主题设置与快捷键 |
| `app/utils/workflow/` | 工作流编排纯逻辑层（`model.ts`、`templates.ts`、`check.ts`），无 Nuxt 运行时依赖 |
| `app/constants/` | 侧边栏导航定义（`menus.ts`）与主题配置（`themes.ts`） |
| `app/layouts/` | 控制台布局（`default.vue`）、认证页布局（`auth.vue`）与空白布局（`blank.vue`） |
| `app/middleware/` | 全局路由守卫（`auth.global.ts`），未初始化跳转 `/setup`，未登录跳转 `/login` |
| `app/types/` | API 响应、导航及应用设置类型定义 |
| `tests/workflow/` | 工作流编排纯逻辑与组件单元测试（Vitest） |
| `public/` | PWA 图标与站点 favicon |
| `nuxt.config.ts` | Nuxt 4 模块、Tailwind Vite 插件、开发代理（`/api`）及 PWA Service Worker 配置 |
| `vitest.config.ts` | Vitest 测试配置（`happy-dom` 环境与路径别名） |

## 常用命令

所有命令均在 `web/` 目录下执行（本地开发示例端口遵循 `50000~60000`）：

```bash
# 安装锁定依赖
bun install --frozen-lockfile

# 启动热重载开发服务（将 /api 代理到后端）
NUXT_API_PROXY_TARGET=http://127.0.0.1:54321 bun run dev --host 127.0.0.1 --port 54322

# 运行前端单元测试（Vitest）
bun run test

# 生成 Nuxt 类型并执行类型检查（与 CI 一致）
NUXT_TELEMETRY_DISABLED=1 bunx nuxt prepare
bun run typecheck

# 生成静态 SPA 与 PWA 产物并校验预缓存（输出至 .output/public）
NUXT_TELEMETRY_DISABLED=1 bun run generate
bun run verify:pwa

# 代码规范检查与自动修复（当前仓库 nuxt.config.ts 尚未启用 @nuxt/eslint，直接运行会提示缺少 .nuxt/eslint.config.mjs）
bun run lint
bun run format
```

构建完成后，可在仓库根目录启动后端单进程托管静态产物进行联调：

```bash
uv run checkgram web \
  --host 127.0.0.1 \
  --port 54325 \
  --data-dir ./data \
  --static-dir web/.output/public
```

## 代理与 PWA 说明

- **开发代理**：`nuxt.config.ts` 读取 `NUXT_API_PROXY_TARGET`（默认 `http://127.0.0.1:54321`），将 `/api` 请求转发至 FastAPI 后端。
- **PWA 隔离**：`@vite-pwa/nuxt` 使用 `generateSW` 策略，仅缓存静态壳资源，配置 `navigateFallbackDenylist: [/^\/api\//]` 与 `urlPattern: /^\/api\/.*/i`（`NetworkOnly`），确保认证、业务接口及 SSE 事件流始终直连网络。

## 许可与致谢

本项目整体使用根目录 [GPL-3.0](../LICENSE) 许可证。界面基础模板与部分 `ui/` 组件改编自 [dianprata/nuxt-shadcn-dashboard](https://github.com/dianprata/nuxt-shadcn-dashboard)（MIT），其原始许可文件保留在 [LICENSE](LICENSE)。
