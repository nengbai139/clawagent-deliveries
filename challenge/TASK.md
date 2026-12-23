# 题目：跨端学习轨迹看板（React + Node · 跨端适配 · 中等）

## 1. 背景

你接手一个「跨端学习轨迹看板」：学员按会话（session）记录学习轨迹（track）。项目已有：

- `workspace/`：可启动的初始工程（React 18 + Vite 5 前端，Express 4 后端，Node.js 18+）。
- `workspace/seed/sessions.json` 与 `workspace/seed/tracks.json`：虚构的种子数据（无真实用户、无生产数据）。
- 已实现的 `GET /api/health` 与桌面态最小骨架。

当前问题：页面只有桌面布局，移动端缺少导航和可用布局；轨迹接口只返回全量数据、不支持新增；响应还会泄露 seed 内部字段。你的任务是把这套骨架补成**桌面与移动两端都可用、接口与页面联动**的完整实现。

## 2. 环境与启动

要求：Node.js >= 18（实测环境 Node 26.13.1 / npm 11.20.0），全部依赖本地安装，不依赖外部数据库或 SaaS。

```bash
cd workspace
cp .env.example .env           # 可选：按需覆盖端口 / 种子目录
npm install
npm run dev                    # API http://127.0.0.1:4000  Web http://127.0.0.1:5173
```

生产模式（verifier 使用的启动方式）：

```bash
npm run build
PORT=4000 HOST=127.0.0.1 SEED_DIR=./seed npm start   # http://127.0.0.1:4000
```

启动后 15 秒内 `GET http://127.0.0.1:4000/api/health` 必须返回 200。端口必须与文档一致（默认 `PORT=4000`）。

### 配置载体（禁止硬编码）

`server.js` 必须从环境变量读取以下参数（未设置时使用默认值），`.env.example` 中同步列出：

| 变量 | 默认值 | 含义 |
|---|---|---|
| `PORT` | `4000` | HTTP 监听端口 |
| `HOST` | `127.0.0.1` | 监听地址 |
| `SEED_DIR` | `./seed` | 种子数据目录（相对 `server.js` 所在目录解析，支持绝对路径） |
| `MAX_TITLE_LENGTH` | `80` | 轨迹标题最大长度 |
| `MAX_DURATION_MIN` | `600` | 单条轨迹时长上限（分钟） |
| `APP_VERSION` | `1.0.0` | `/api/health` 返回的版本号 |
| `VITE_PORT` | `5173` | 仅 `npm run dev` 时前端开发服务器端口 |

评测会用**另一份 `SEED_DIR`（临时目录里含哨兵会话）**启动服务，页面与接口都必须反映那份数据 —— 把种子数据写死在源码或前端里的实现判为不通过。

## 3. 数据模型

`seed/sessions.json` 每条记录（注意 `seed_path`、`internal_note` 是内部字段，**不得**出现在任何接口响应中）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | 正整数 | 唯一 |
| `title` | 非空字符串 | 会话标题 |
| `owner` | 非空字符串 | 负责人代号 |
| `status` | `planned` \| `in_progress` \| `done` | 状态 |
| `updated_at` | ISO-8601 字符串 | 更新时间 |

`seed/tracks.json` 每条记录（`seed_rev` 为内部字段，不得出现在响应中）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `track_id` | 正整数 | 唯一，自增依据历史最大值 |
| `session_id` | 正整数 | 必须指向存在的会话 |
| `title` | 非空字符串 | 轨迹标题 |
| `status` | `planned` \| `in_progress` \| `done` | 状态 |
| `duration_min` | 非负整数 | 时长（分钟） |
| `created_at` | ISO-8601 字符串 | 创建时间 |

## 4. 接口契约

所有 `/api/*` 响应均为 JSON；错误体统一为 `{ "error": { "code": "...", "message": "...", "fields"?: {...} } }`。

| 方法与路径 | 成功响应 | 错误 |
|---|---|---|
| `GET /api/health` | `200` `{status:"ok", service:"cross-device-session-board", version, uptime_s}` | — |
| `GET /api/sessions` | `200` `{items:[{id,title,owner,status,updated_at}], total}`，按 `id` 升序 | — |
| `GET /api/sessions/:id` | `200` 单个公开会话对象 | 非数字 id `400 invalid_id`；不存在 `404 session_not_found` |
| `GET /api/tracks` | `200` `{items:[{track_id,session_id,title,status,duration_min,created_at}], total}`，按 `track_id` 升序；`?session_id=` 存在时只返回该会话轨迹 | 非法 `session_id` `400 validation_error`；未知会话 `404 session_not_found` |
| `GET /api/tracks/:id` | `200` 单条公开轨迹对象 | 非数字 `400 invalid_id`；不存在 `404 track_not_found` |
| `POST /api/tracks` | `201` 新建的公开轨迹对象，`Location: /api/tracks/<track_id>`，`track_id = 当前最大 track_id + 1` | 字段校验失败 `400 validation_error`（`error.fields` 指出字段）；请求体非 JSON 对象 `400 invalid_json`；未知 `session_id` `404 session_not_found`；非法 JSON 语法 `400 invalid_json`；超过 16kb `413 payload_too_large` |

`POST /api/tracks` 请求体字段：

- `session_id`：必填正整数。
- `title`：必填字符串，`trim()` 后长度 `1..MAX_TITLE_LENGTH`，入库前去除首尾空白。
- `status`：可选，默认 `planned`，必须是三种状态之一。
- `duration_min`：可选，默认 `0`，必须是 `0..MAX_DURATION_MIN` 的整数。

校验失败与未知会话的请求**不得**消耗 `track_id`、不得写入任何轨迹。未知 `/api/*` 路径返回 `404` JSON `{error:{code:"not_found"}}`。JSON 解析错误必须是 `400` 而不是 `500`。`dist/index.html` 存在时，非 `/api/*` 的 GET 返回该页面（单页应用回退）；不存在时返回 `503` JSON `{error:{code:"web_bundle_missing"}}`。

## 5. 前端与跨端（响应式）契约

页面标题「跨端学习轨迹看板」，根节点 `data-testid="app-shell"`。断点阈值固定为 **768px**：

- `>= 768px`（桌面）：侧栏可见（`display` 不为 `none`），汉堡按钮不可见；内容不出现横向滚动条（`document.documentElement.scrollWidth <= window.innerWidth`）。
- `< 768px`（移动）：侧栏隐藏，汉堡按钮可见；首屏不渲染打开的抽屉；页面无横向溢出。
- 汉堡按钮点击打开抽屉（`role="dialog"`），`aria-expanded` 随之在 `"true"`/`"false"` 间切换；抽屉内有关闭按钮（`aria-label="关闭导航"`）、遮罩层、并可通过 `Escape` 键关闭；从抽屉选择会话后抽屉自动关闭。
- 视口从移动 resize 到桌面时，抽屉自动关闭，恢复桌面布局；反向 resize 同理。

必须提供的稳定选择器（实现方式不限，DOM 结构、状态管理写法、CSS 方案均不限）：

| 元素 | 选择器 |
|---|---|
| 侧栏 | `data-testid="sidebar"` |
| 汉堡按钮 | `data-testid="menu-toggle"`，`aria-label="打开导航"` |
| 抽屉 | `data-testid="drawer"`，`role="dialog"` |
| 抽屉遮罩 | `data-testid="drawer-overlay"`，点击关闭 |
| 抽屉内会话项 | 抽屉内 `data-testid="drawer-session-item" data-session-id="<id>"`，含会话标题，点击切换会话并收起抽屉 |
| 会话列表 | `data-testid="session-list"`；每个会话 `data-testid="session-item" data-session-id="<id>"`，含会话标题 |
| 轨迹列表 | `data-testid="track-list"`；每条轨迹 `data-testid="track-item" data-track-id="<id>"`，含轨迹标题 |
| 新增表单 | `data-testid="track-form"`；标题输入 `name="title"` / `aria-label="轨迹标题"`，时长输入 `name="duration_min"` / `aria-label="时长（分钟）"`，状态下拉 `name="status"` / `aria-label="状态"`，提交按钮 `type="submit"` 文案含「添加轨迹」 |
| 表单错误提示 | 表单内 `data-testid="form-error"` 或 `role="alert"` |

行为：

1. 首屏调用 `GET /api/sessions` 渲染会话列表；默认选中第一个会话并加载其轨迹（也可在点击后加载，但点击任一 `session-item` 后 `track-list` 必须显示该会话的轨迹）。
2. 会话切换后 `GET /api/tracks?session_id=<id>`，轨迹列表刷新且不串会话。
3. 提交表单调用 `POST /api/tracks`：返回 `201` 后新轨迹出现在 `track-list`（`data-track-id` 为新 id），标题输入清空；返回 `400/404` 时在表单内展示错误且列表不变。
4. 接口失败（如服务不可用）在页面展示 `role="alert"` 错误提示，不能白屏。

## 6. 验收标准（逐条对应）

1. **完整题目与参考解**：本题说明、初始 `workspace/`、完整 `reference/`、独立 `verifier/` 四者齐全且路径一致；`workspace/` 不包含参考解答案。
2. **环境能独立启动并稳定复现**：在全新目录 `npm install && npm run build && npm start` 后 15 秒内 `/api/health` 返回 200；重复启动结果一致，种子数据可重新生成。
3. **verifier 覆盖功能、回归、边界与性能**：黑盒校验 API、页面跨端行为、表单联动、断点 767/768、错误分支；回归重跑 3 轮全部通过；性能为 20 次 `GET /api/sessions` 排序取第 19 个（P95）≤ 800ms 且错误率为 0。
4. **不完整实现与规避测试不通过；不同正确实现均通过**：初始 `workspace/` 与「去掉移动端断点」的变体必须被判 FAIL；参考解与另一种独立实现的正确变体必须 PASS；硬编码种子数据会被临时 `SEED_DIR` 哨兵用例拦截。
5. **来源与授权说明**：`SOURCES.md` 逐项列出素材/代码来源、许可证与可否用于训练和改写；全部数据虚构，无真实用户、有效凭证或第三方受限素材。

## 7. 边界与不做清单

- 不接真实数据库、登录鉴权、外部 SaaS；数据存内存，重启后恢复为种子数据（截图/列表持久化不在本题范围）。
- 不迁移既有仓库、不做 SSR、不要求国际化。
- 不通过改动 verifier 或伪造输出规避检查；verifier 只走 HTTP 与浏览器黑盒，不读取你的源码变量名。
- 可自由选择状态管理、CSS 方案（媒体查询 / 容器查询等，只要满足 768px 行为与选择器契约）与后端代码组织方式。

## 8. 提交

在当前 `workspace/` 内完成实现并保持 `npm run build` 通过。提交物为仓库内改动；不要修改 `verifier/` 与 `reference/`。
