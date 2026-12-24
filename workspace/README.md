# 会员档案编辑 · 需求变更题（React + Node）

## 背景

会员档案页目前使用**单值会籍**（`members.legacy_role`）：一位会员只能有一个会籍等级。
业务需求变更：会籍升级为**多值会籍**（一位会员可同时拥有多个会籍，如 `gold` + `family`），
同时必须**保留历史**——旧版单值会籍记录已经在 `member_history` 表里，不允许改写、删除或补造；
每次有效变更需要**追加**新的 `member_history` 记录。

本 workspace 已经能启动，但路由与页面还是旧版单值实现（功能不完整），需要你完成需求变更。

## 运行环境

- Node.js ≥ 22（本仓库在 Node v26.13.1 / npm 11.20.0 实测）
- 依赖：React 18.3.1、Express 4.22.3、better-sqlite3 13.2.0、esbuild 0.28.2（版本在 `package.json` 锁定）
- 数据库：本地 SQLite 文件 `data/members.db`，启动时自动建表并写入虚构种子数据；无外部服务、无密钥

## 快速开始

```bash
# 在仓库根目录
npm install
npm start                      # 构建前端并启动在 http://127.0.0.1:3100
# 或者单独验证：
node verifier/check.mjs --solution --json
```

启动后可访问 `http://127.0.0.1:3100/`，种子会员：`m-1001`（林小满（虚构），旧单值会籍 `silver`）、
`m-1002`（周远（虚构），旧单值会籍 `gold`）。所有数据均为虚构种子数据。

## 需求变更规格

### 1. 接口契约

- `GET /api/members/:id`
  - 200：`{ member: {...}, member_roles: string[], history: [{id, field, old_value, new_value, changed_at, source}, ...] }`
  - 404：`{ error: "member_not_found" }`
- `POST /api/members/:id/roles`
  - 请求体必须是 JSON：`{ "member_id": "m-1001", "member_roles": ["gold", "family"] }`
  - 校验：
    - `member_id` 或 `member_roles` 缺失 / 类型不对 / `member_roles` 为空数组 ⇒ 400
    - `member_id` 与路径 `:id` 不一致 ⇒ 400
    - 会籍值不在允许集合 `silver|gold|family|student|corporate` / 含重复值 ⇒ 400
    - 会员不存在 ⇒ 404
  - 成功（首次提交）：201，事务内完成：
    1. 先查 `member_history` 中原有单值记录（必须存在，旧记录永不改写/删除）；
    2. 以本次 `member_roles` 作为当前多值会籍写入 `member_roles` 明细表；
    3. 向 `member_history` **追加**一条 `field="member_roles"` 记录，
       `old_value` 为上次变更值（或旧单值），`new_value` 为 `JSON.stringify(member_roles)`；
    4. 返回 `{ member_id, member_roles, duplicate: false, history_id, legacy_preserved: true }`
  - 幂等：重复提交与最近一次完全相同（同 `member_id` + 同顺序 `member_roles`）⇒ 200，
    `duplicate: true`，不新增 `member_roles` 行，也不追加 `member_history` 行
  - 被拒绝的请求不得产生任何写入副作用

### 2. 数据口径

- `member_history` 里的种子行 `field="member_role"`、`new_value="silver"`（m-1001）是原始单值记录，
  `id`、`old_value`、`new_value`、`changed_at`、`source` 必须逐字段保持不变。
- 新提交只在 `member_history` 追加新行；不得修改/删除旧行，也不得为旧值补造记录。
- `member_roles` 明细表保存当前多值会籍（再次修改时替换当前明细，历史留在 `member_history`）。

### 3. 页面契约（可访问性 / 文本）

- 页面加载 `m-1001`，显示会员姓名、旧版会籍保留徽标（包含文本 `Legacy` 与原值 `silver`）、
  `member_roles` 可选项（每个选项的可访问名称 `会籍选项 <role>`，如 `会籍选项 gold`）、
  `保存会籍` 按钮，以及会籍变更历史。
- 点击保存后向 `POST /api/members/:id/roles` 提交 `{member_id, member_roles}` 数组，
  成功后页面显示文本 `保存成功` 并刷新数据。
- 前端只要求语义文本与可访问名称，不限定 class 名或组件拆分方式。

### 4. 验收与评分

- 自动验收命令：`node verifier/check.mjs`（评估 `workspace/` 当前实现）或
  `node verifier/check.mjs --solution`（叠加 `solution/` 参考解后评估）。
- 8 项断言：服务启动 ≤60s、种子基线、多值写入、旧记录保留+新记录追加、缺字段拒绝 400、
  重复提交幂等、P95 延迟（10 次连续请求，阈值 500ms，5xx 错误率 0）、页面交互（Legacy 展示+多值提交）。
- 任一断言失败判定不合格；只返回固定快照或改写旧记录的处理会被判失败。
