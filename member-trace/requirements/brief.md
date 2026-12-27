# 题目需求说明：会籍状态流转与操作审计追溯

本文件是本题的**唯一口径来源**：作答者按此实现，独立 verifier 也按此断言。
所有数据均为虚构测试数据，不需要外部账号、数据库或密钥。

## 1. 场景与目标

会员管理后台需要支持会籍（`membership_records`）的状态流转，并把每次流转写入操作日志
（`membership_op_logs`）以供审计追溯。前后端需联动：

- 后端提供会籍列表、操作日志查询与状态流转接口，流转需满足状态机、事务、行锁与幂等要求；
- 前端使用 Vue 3 页面展示会籍列表与所选会籍的操作日志，并提供状态流转表单与错误提示；
- 数据库结构由 Flyway 迁移脚本创建，并带 3 条虚构会籍与 1 条历史日志作为种子数据。

## 2. 范围边界

**做**：上述会籍列表/日志/流转接口、Vue 页面、迁移脚本与种子数据。

**不做**：移动端适配、多租户权限体系、消息推送、真实支付/短信、部署运维文档。

## 3. 数据模型与迁移

迁移文件固定为 `src/main/resources/db/migration/V1__init.sql`，由 Flyway 在空库启动时自动执行；
SQL 必须同时兼容 **MySQL 8.0** 与 **H2 2.x（`MODE=MySQL;DATABASE_TO_LOWER=TRUE;CASE_INSENSITIVE_IDENTIFIERS=TRUE`）**。

### 3.1 `membership_records`

| 列 | 类型 | 可空 | 说明 |
|---|---|---|---|
| `id` | `BIGINT` 自增主键 | 否 | 会籍主键 |
| `member_no` | `VARCHAR(32)` | 否 | 会员编号，**唯一约束** |
| `member_name` | `VARCHAR(64)` | 否 | 姓名 |
| `level` | `VARCHAR(16)` | 否 | `SILVER` / `GOLD` / `PLATINUM` |
| `status` | `VARCHAR(16)` | 否 | `ACTIVE` / `FROZEN` / `CANCELLED` |
| `created_at` | `TIMESTAMP` 默认当前时间 | 否 | 创建时间 |
| `updated_at` | `TIMESTAMP` 默认当前时间 | 否 | 更新时间 |

### 3.2 `membership_op_logs`

| 列 | 类型 | 可空 | 说明 |
|---|---|---|---|
| `id` | `BIGINT` 自增主键 | 否 | 日志主键 |
| `membership_id` | `BIGINT` | 否 | 外键 → `membership_records.id` |
| `from_status` | `VARCHAR(16)` | 否 | 变更前状态 |
| `to_status` | `VARCHAR(16)` | 否 | 变更后状态 |
| `operator` | `VARCHAR(64)` | 否 | 操作人 |
| `remark` | `VARCHAR(255)` | 是 | 备注 |
| `request_id` | `VARCHAR(64)` | 否 | 幂等键 |
| `created_at` | `TIMESTAMP` 默认当前时间 | 否 | 操作时间 |

约束：

- `membership_records.member_no` 唯一约束；
- `membership_op_logs (membership_id, request_id)` 联合唯一约束（幂等 + 防重复审计）；
- `membership_op_logs.membership_id` 外键引用 `membership_records.id`；
- 状态/等级取值建议加 `CHECK` 约束，且非空/可空性须与上表一致；
- `membership_op_logs (membership_id)` 普通索引。

### 3.3 种子数据（虚构）

`membership_records` 固定 3 行（按 `id` 1..3）：

| id | member_no | member_name | level | status |
|---|---|---|---|---|
| 1 | `M-1001` | 林晓（虚构） | `GOLD` | `ACTIVE` |
| 2 | `M-1002` | 周远（虚构） | `SILVER` | `FROZEN` |
| 3 | `M-1003` | 陈默（虚构） | `PLATINUM` | `CANCELLED` |

`membership_op_logs` 固定 1 行种子日志：

| membership_id | from_status | to_status | operator | remark | request_id |
|---|---|---|---|---|---|
| 2 | `ACTIVE` | `FROZEN` | `system-seed` | 初始数据：会籍冻结 | `seed-log-0002` |

## 4. 状态机

| 当前状态 | 允许的目标状态 |
|---|---|
| `ACTIVE` | `FROZEN`、`CANCELLED` |
| `FROZEN` | `ACTIVE`、`CANCELLED` |
| `CANCELLED` | 无（终态） |

状态取值大小写敏感；其他取值视为非法。

## 5. API 契约

基础路径 `/api`，JSON UTF-8。统一响应结构：

```json
{"code": "ok", "message": "success", "data": <payload>}
```

失败时 `data` 为 `null`，`code` 为错误码：

| HTTP | code | 触发条件 |
|---|---|---|
| 400 | `validation_error` | 请求体为空、必填字段缺失/空白、字段超长、状态枚举非法、JSON 无法解析 |
| 404 | `membership_not_found` | 会籍 id 不存在 |
| 409 | `status_mismatch` | 请求 `fromStatus` 与数据库当前状态不一致 |
| 409 | `invalid_transition` | 状态机不允许该流转（含终态流出、同状态流转） |
| 409 | `duplicate_request` | 唯一约束冲突兜底 |
| 500 | `internal_error` | 未预期错误（不得用于正常业务拒绝） |

### 5.1 `GET /api/health`

200，`data = {"status": "UP", "service": "member-trace"}`（`service` 可选）。

### 5.2 `GET /api/membership/records`

查询参数（均可选）：`status`（精确过滤，非法枚举 → 400 `validation_error`）、
`keyword`（对 `member_no`/`member_name` 模糊匹配）。

200，`data` 为数组，按 `id` 升序；每项字段：

`id`、`memberNo`、`memberName`、`level`、`status`、`createdAt`、`updatedAt`。

### 5.3 `GET /api/membership/records/{id}/logs`

会籍不存在 → 404 `membership_not_found`。

200，`data` 为数组，按 `id` 升序；每项字段：

`id`、`membershipId`、`fromStatus`、`toStatus`、`operator`、`remark`、`requestId`、`createdAt`。

### 5.4 `POST /api/membership/transition`

请求体字段：

| 字段 | 必填 | 约束 |
|---|---|---|
| `membershipId` | 是 | 正整数 |
| `fromStatus` | 是 | `ACTIVE` / `FROZEN` / `CANCELLED` |
| `toStatus` | 是 | `ACTIVE` / `FROZEN` / `CANCELLED` |
| `operator` | 是 | 非空白，长度 ≤ 64 |
| `remark` | 否 | 可空，长度 ≤ 255 |
| `requestId` | 是 | 非空白，长度 ≤ 64 |

处理语义（单事务）：

1. `SELECT ... FROM membership_records WHERE id = ? FOR UPDATE` 锁定会籍行；不存在 → 404 `membership_not_found`。
2. 行锁后按 `(membership_id, request_id)` 查已有日志：若存在，直接返回 200 幂等重放结果
   （`idempotent=true`、返回原 `logId`、不更新状态、不新增日志）。
3. 校验 `fromStatus == 当前状态`，否则 409 `status_mismatch`。
4. 校验状态机，不允许则 409 `invalid_transition`。
5. 更新 `status` 与 `updated_at`，并在同一事务插入 `membership_op_logs`；任一步失败整体回滚。

200 响应 `data` 字段：

`membershipId`、`memberNo`、`status`（流转后/当前状态）、`fromStatus`、`toStatus`、`logId`（正整数）、
`idempotent`（首次 `false`；重放 `true`）。

## 6. 并发口径

对同一会籍并发提交相互冲突的流转（相同 `fromStatus`，不同 `toStatus`，不同 `requestId`）：

- 恰好 1 个请求返回 200，其余返回 409（`status_mismatch` 或 `invalid_transition`）；
- 不得出现 5xx 或死锁；
- 最终状态等于成功请求的 `toStatus`；
- 操作日志只新增 1 条，且其 `to_status`/`request_id` 与成功请求一致。

## 7. 前端交互要求（Vue 3 + Vite + axios）

初始 workspace 已提供 `src/utils/membership.js` 与 `src/api/membership.js` 的导出签名（TODO 骨架），
请在**沿用这些导出名**的前提下补全实现，并在 `src/views/MemberTrace.vue` 中调用：

- `src/utils/membership.js`：
  - `targetsFor(status)`：返回该状态允许的目标状态数组（未知状态返回 `[]`）；
  - `statusLabel(status)`：返回中文展示名（`ACTIVE`→正常、`FROZEN`→冻结、`CANCELLED`→注销），未知值回退为原值；
  - `formatApiError(error)`：优先返回后端 `error.response.data.message`，否则回退 `error.message` 或非空提示；
  - `createRequestId()`：返回以 `req-` 开头的非空唯一字符串。
- `src/api/membership.js`：用 axios 实现并导出 `listRecords`、`listLogs`、`submitTransition`，
  分别调用 `GET /membership/records`、`GET /membership/records/{id}/logs`、`POST /membership/transition`
  （`baseURL` 为 `VITE_API_BASE` 或 `/api`，响应 `code !== "ok"` 时抛出错误）。
- `src/views/MemberTrace.vue`：
  - 页面展示会籍列表，支持按状态筛选与关键词搜索；
  - 点击/选中某条会籍后展示其操作日志，并显示状态流转表单；
  - 表单的目标状态选项**随当前会籍状态联动**（只列出 `targetsFor(当前状态)`；终态无选项并提示）；
  - 提交时携带当前 `fromStatus`、目标 `toStatus`、操作人、备注，并用 `createRequestId()` 生成 `requestId`；
  - 成功提示并刷新列表与日志；接口失败（如 409/400）时在页面展示 `formatApiError(err)`（即后端 `message`）；
  - `npm run build` 必须成功产出 `dist/`。

## 8. 性能与判定口径

- 接口响应 P95：每轮连续 50 次 `GET /api/membership/records`，取升序第 48 位耗时；
- 共 3 轮，阈值 ≤ 300ms；错误率 = 非 200 或 `code != "ok"` 响应数 / 总请求数，必须为 0；
- 迁移结构比对：空库执行 V1 后，逐项比对表、列名/类型/可空性、主键、唯一约束、外键与种子行数；
- 回归：verifier 会注入缺陷样例（硬编码返回、漏写审计日志、缺少唯一约束），必须判不通过；
  同时用不同正确实现变体（`verifier/fixtures/variants/alt_correct`）覆盖参考解，功能/并发/迁移/前端探针必须全部通过。

## 9. 环境约定

- JDK 17（Maven 编译目标 17）、Maven 3.9、Spring Boot 3.2.5、Flyway 9.22.3；
- Node 18+、Vue 3.4、Vite 5.4、axios 1.7；
- 数据库：MySQL 8.0，或 H2 2.x（`MODE=MySQL`，无需外部服务）；
- 后端默认端口 **8080**（`SERVER_PORT` 可覆盖）；前端开发服务器 **5173**，`/api` 代理到
  `http://localhost:8080`（`VITE_PROXY_TARGET` 可覆盖）；数据库连接全部由环境变量注入，见根 `README.md`。
