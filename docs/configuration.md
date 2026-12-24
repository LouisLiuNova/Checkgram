# Checkgram TOML 配置参考

Checkgram v2.1.0 在 Web 面板的可视化编辑与原生 CLI（`validate`、`run`、`serve`）及配置导入/导出之间共用同一套 TOML 配置契约。仓库根目录的 [`config.toml`](../config.toml) 是可直接导入或运行的最小示例。

配置文件只描述账号别名、目标 Bot、执行时间和工作流步骤；Telegram `api_id`、`api_hash`、手机号、验证码、2FA 密码和 `StringSession` 均不写入此文件。

> **生效方式差异**：在 Web 面板中新建/编辑工作流或导入 TOML 时，保存即自动热生效，无需重启容器；在原生 CLI `serve` 模式下，修改 `config.toml` 后需要重启进程才会重新加载。

## 完整示例

下面的示例展示了一个“发送命令 → 等待回复 → 必要时点击按钮 → 根据结果结束”的工作流。复制后请按实际目标修改 `target`、`times`、发送文本、按钮文字和回复匹配值。

```toml
[app]
timezone = "Asia/Shanghai"
step_timeout = 30

[[workflows]]
id = "daily-checkin"
account = "primary"
target = "@target_bot"
times = ["08:00", "20:00"]

[[workflows.steps]]
id = "start"
type = "send"
text = "/start"
next = "result"

[[workflows.steps]]
id = "result"
type = "wait"
timeout = 45

[[workflows.steps.cases]]
id = "success"
match = "contains"
value = "签到成功"
next = "success"

[[workflows.steps.cases]]
id = "already-done"
match = "contains"
value = "今日已签到"
next = "success"

[[workflows.steps.cases]]
id = "need-confirm"
match = "contains"
value = "请确认"
next = "confirm"

[[workflows.steps]]
id = "confirm"
type = "click"
text = "确认"
timeout = 30

[[workflows.steps.cases]]
id = "confirmed"
match = "contains"
value = "签到成功"
next = "success"

[[workflows.steps.cases]]
id = "rejected"
match = "contains"
value = "失败"
next = "failure"
```

配置中不单独声明账号表。先在 Web 面板 **Telegram 账号** 页（或通过 CLI `auth ACCOUNT_ID`）创建每个本地账号，再增加 workflow 并用 `account` 引用对应的本地账号 ID：

```toml
[[workflows]]
id = "secondary-checkin"
account = "secondary"
target = "@target_bot"
times = ["09:00"]

[[workflows.steps]]
id = "start"
type = "send"
text = "/start"
next = "result"

[[workflows.steps]]
id = "result"
type = "wait"

[[workflows.steps.cases]]
id = "ok"
match = "contains"
value = "签到成功"
next = "success"
```

## 配置结构

TOML 中的 `[[...]]` 表示数组中的一项，因此每个工作流、步骤和条件都要重复对应的表头。所有字段均区分字符串和数字：例如 `step_timeout = 30` 正确，而 `step_timeout = "30"` 会被拒绝。

| 路径 | 必填字段 | 说明 |
| --- | --- | --- |
| `[app]` | `timezone`、`step_timeout` | 全局运行设置。`timezone` 使用 IANA 时区；`step_timeout` 是未单独设置步骤超时时使用的默认秒数。 |
| `[[workflows]]` | `id`、`account`、`target`、`times`、`steps` | 一个可独立调度或手动执行的工作流。`account` 是本地账号 ID；`target` 通常填写目标 Bot 的公开用户名。 |
| `[[workflows.steps]]` | `id`、`type` | 按顺序执行的步骤。`id` 在当前 workflow 内唯一，分支只能跳到后面的步骤。 |
| `[[workflows.steps.cases]]` | `id`、`match`、`value`、`next` | `wait` 或 `click` 收到事件后的匹配分支。`id` 只需在当前步骤内唯一。 |

## `[app]` 全局设置

- `timezone`：必填的 IANA 时区，例如 `Asia/Shanghai`、`Asia/Tokyo` 或 `UTC`。它同时决定 `times` 与总览统计日期的解释方式；不要填写 `CST`、`GMT+8` 这类不明确的缩写。
- `step_timeout`：必填正整数，单位为秒。每个步骤都可以用自己的 `timeout` 覆盖它。该值只控制单步等待或操作的最长时间，不会改变每轮固定 1 小时的总预算。

调度器只等待严格晚于当前时刻的下一次时间。例如当前本地时间已经是 `08:00`，`times = ["08:00"]` 会安排到第二天 `08:00`，不会立即补跑。进程重启也不会补执行已经错过的时间。

## 账号 ID 约束

- `account` 是 Checkgram 本地别名，同时决定 `--data-dir/<id>.session` 的文件名；
- 只能使用字母、数字、`.`、`_` 和 `-`，长度为 1–64 个字符，且必须以字母或数字开头；
- 每个 Telegram 账号使用独立 session 文件，但所有账号共用同一套 `api_id` 与 `api_hash`（可在 Web 面板加密保存，或通过环境变量 `TELEGRAM_API_ID` / `TELEGRAM_API_HASH` 提供回退）；
- 在 CLI 模式下通过 `uv run checkgram auth <account_id> --data-dir ./data` 逐个认证；覆盖已有同名 session 时需输入完整的 `yes` 确认。

## `[[workflows]]` 工作流设置

```toml
[[workflows]]
id = "daily-checkin"
account = "primary"
target = "@target_bot"
times = ["08:00", "20:00"]
```

- `id`：工作流唯一标识。CLI 手动执行时使用 `checkgram run <id>`。
- `account`：要使用的本地账号 ID。可以先导入配置，再在面板或 CLI 中补充对应账号。
- `target`：Telegram 目标，通常是公开 Bot 用户名，例如 `@target_bot`。不支持填写 BotFather token 或手机号。
- `times`：至少一个 `HH:MM` 字符串，可填写多个时间；必须是两位小时和两位分钟（如 `"08:00"`，不能写 `"8:00"`）。
- `steps`：至少一个步骤，按出现顺序排列。每个 workflow 的第一步是入口。

## `[[workflows.steps]]` 步骤

每个步骤都需要唯一的 `id` 和 `type`，支持三种类型：

| `type` | 用途 | 字段要求和行为 |
| --- | --- | --- |
| `send` | 向 `target` 发送文本 | 必须有 `text` 和 `next`，不能有 `cases`。发送后立即进入 `next`；返回的消息可供后续 `click` 使用。 |
| `wait` | 等待目标产生回复或事件 | 必须有至少一个 `cases`，不需要 `text`。会匹配新的消息、编辑后的消息或 callback answer。 |
| `click` | 点击上一步回复中的按钮 | 必须有 `text` 和至少一个 `cases`。默认按按钮可见文字精确匹配；可设置 `button_match = "contains"` 按文字片段匹配。点击后继续等待并匹配 `cases`。 |

通用字段：

- `timeout`：可选正整数，单位为秒，覆盖 `[app].step_timeout`；实际仍受当前轮剩余 1 小时预算限制。
- `timeout_next`：仅 `wait` 可用。若在等待时间内未收到当前 Bot 的相关回复，跳转到指定的后续步骤或终态；未设置时按超时失败处理。收到相关但未匹配的回复仍视为失败，不走该分支。
- `next`：`send` 使用的后继步骤，也可指向终态 `success` 或 `failure`。`wait` 与 `click` 的后继目标写在各自 `cases.next` 中。
- `text`：`send` 为发送文本；`click` 为目标按钮的可见文字或片段。
- `button_match`：仅 `click` 可用，取值 `exact`（默认）或 `contains`。片段匹配必须恰好命中一个按钮；命中多个按钮会失败，不会任选其一。

跳转规则限制为前向无环：目标只能是后面定义的步骤、`success` 或 `failure`。不允许跳回前面的步骤，也不允许形成循环。建议以 `send` 作为第一步，以便建立目标会话并获取后续 `click` 所需的消息上下文。

### 按钮安全限制

`click` 只接受 callback button 和普通文字 reply keyboard。URL、WebApp、支付、验证码、请求手机号和请求位置按钮会被拒绝；按钮文字缺失或匹配多个按钮也会失败。`button_match = "contains"` 不会放宽按钮类型限制。

## `[[workflows.steps.cases]]` 条件分支

```toml
[[workflows.steps.cases]]
id = "success"
match = "contains"
value = "签到成功"
next = "success"
```

- `id`：当前步骤内的条件名称，用于识别与日志。
- `match`：只能是 `exact` 或 `contains`（忽略大小写并去除首尾空白，不执行正则）。
- `value`：非空匹配文本。
- `next`：匹配成功后的后继步骤，或终态 `success` / `failure`。

多个 case 按顺序依次检查，命中第一个即跳转。请把更具体的条件放在更宽泛的 `contains` 条件前面（例如“签到失败”放在“签到”前面）。`click` 步骤收到 callback answer 时，待匹配文本为 callback data；收到普通消息时，待匹配文本为消息正文。

## 常见步骤片段

只发送后立即结束：

```toml
[[workflows.steps]]
id = "send-command"
type = "send"
text = "/start"
next = "success"
```

等待成功或失败回复：

```toml
[[workflows.steps]]
id = "result"
type = "wait"
timeout = 45

[[workflows.steps.cases]]
id = "ok"
match = "contains"
value = "成功"
next = "success"

[[workflows.steps.cases]]
id = "failed"
match = "contains"
value = "失败"
next = "failure"
```

等待回复后点击按钮，再等待点击结果：

```toml
[[workflows.steps]]
id = "question"
type = "wait"

[[workflows.steps.cases]]
id = "has-confirm-button"
match = "contains"
value = "请选择"
next = "confirm"

[[workflows.steps]]
id = "confirm"
type = "click"
text = "确认"

[[workflows.steps.cases]]
id = "done"
match = "contains"
value = "完成"
next = "success"
```

## 离线校验与排错

```bash
# 仅离线校验 TOML 语法、类型、引用格式与跳转关系（不连接 Telegram）
uv run checkgram validate --config config.toml

# 同时检查 --data-dir 中是否已存在所引用的账号 session
uv run checkgram validate --config config.toml --data-dir ./data
```

校验失败时错误会带出具体配置路径（例如 `workflows[0].steps[1].cases[0].next`）。常见错误包括：把 `08:00` 写成 `8:00`、使用不安全的 `account` ID、步骤向前跳转、给 `wait`/`click` 漏写 `cases`，或给 `send` 误加 `cases`。

在 Web 面板的 **工作流** 页面中，可直接点击 **导入 TOML** / **导出 TOML** 进行双向同步。

## Web 可视化编排器说明

Web 面板新建/编辑工作流与上述 TOML 契约完全一致（不改变配置字段与后端校验语义）：

- **模板创建**：新建时可从「简单签到」「带按钮签到」「带答题签到（复杂示例）」「空白」四个模板快速起步；工作流标识 ID 与步骤标识会自动生成并隐藏在「高级设置」中。
- **句子式步骤与插入**：步骤卡片用自然语言描述发送内容、按钮点击和回复判断，并明示“其他回复 → 结束：失败”的默认规则；点击分割线中央的 `+` 即可插入步骤，系统会自动维护上一步跳转与步骤引用。
- **中文实时检查**：编辑时实时汇总所有问题并定位到对应步骤，支持对往前跳等常见问题一键自动修复；保存前仍以服务端校验为准。存在未保存修改时，离开页面或刷新会弹出确认提示。
- **交互式流程图**：支持拖动节点、拖动空白处平移、滚轮缩放、小地图与全屏查看；悬停连线或节点内分支行可置顶高亮该路径并显示完整条件气泡。工具栏提供 **一键整理**（快捷键 `L`）、**适应画布**（快捷键 `F`）、放大/缩小（`+` / `-`）、纵向/横向切换以及「默认失败线」显隐开关。窄屏（`< xl`）下流程图位于编辑器上方并支持折叠/展开。手动摆放的节点位置保存在当前浏览器 `localStorage` 中，清除缓存后会重新自动整理。
