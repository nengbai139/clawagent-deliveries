# 需求说明（用户轨迹采集与查询 · 接口联调）

## 1. 场景

用户轨迹（事件）采集与查询系统由两部分组成：

- **Node 服务端**（Express + SQLite/sql.js）：接收事件上报、按用户查询轨迹。
- **React 前端**（React 18 + Vite）：提供事件上报表单与轨迹查询页面，调用上述接口。

初始 workspace（`workspace/`）已给出路由骨架、SQLite 连接、鉴权和页面结构，但有三处缺口待补齐（见 §4）。
参考解在 `solution/`，独立校验器在 `verifier/`。

## 2. 接口契约

所有错误响应统一为：

```json
{ "error": { "code": "<error_code>", "message": "<human readable>" } }
```

校验错误额外带 `"fields": ["<字段名>", ...]`，列出出错字段。

### 2.1 `GET /health`

- 无需鉴权。
- `200` `{ "status": "ok" }`。

### 2.2 `POST /api/events`

- 需要鉴权：请求头 `Authorization: Bearer <API_TOKEN>`，缺失或错误返回
  `401` `{ "error": { "code": "unauthorized" } }`。
- 请求体（JSON）：

| 字段 | 必填 | 类型 | 说明 |
|---|---|---|---|
| `userId` | 是 | string（非空） | 用户标识 |
| `eventType` | 是 | string（非空） | 事件类型，如 `page_view`、`button_click` |
| `timestamp` | 是 | string | 可被 `Date` 解析的时间，响应中归一化为 UTC ISO-8601（`toISOString()`） |
| `eventId` | 否 | string（非空） | 幂等键；省略时由服务端生成 UUID |

- 校验失败：`400` `{ "error": { "code": "validation_error", "fields": [...] } }`，
  `fields` 必须包含所有非法/缺失的字段名（`userId` / `eventType` / `timestamp` / `eventId`）。
- 成功首次写入：`201`
  ```json
  {
    "event": { "eventId": "...", "userId": "...", "eventType": "...", "timestamp": "<UTC ISO>", "receivedAt": "<UTC ISO>" },
    "idempotent": false
  }
  ```
- **幂等（按 `eventId`）**：同一 `eventId` 重复上报且载荷（`userId` / `eventType` / 归一化后的 `timestamp`）一致时，
  返回 `200`、`"idempotent": true`、`event` 为首次写入的记录，**不得新增记录**。
  同一 `eventId` 但载荷不同时返回 `409` `{ "error": { "code": "idempotency_conflict" } }`。
- 请求体不是合法 JSON：`400` `{ "error": { "code": "invalid_json" } }`。

### 2.3 `GET /api/trajectory/:userId`

- 需要鉴权：同 2.2，未鉴权返回 `401` `unauthorized`。
- 查询参数：

| 参数 | 默认 | 取值范围 | 说明 |
|---|---|---|---|
| `page` | `1` | 整数，`1 <= page <= 1000000` | 页码，从 1 开始 |
| `pageSize` | `20` | 整数，`1 <= pageSize <= 100` | 每页条数 |

- 参数非法（含非整数、`pageSize=0`、`pageSize=101`、`page<1` 等）：
  `400` `{ "error": { "code": "validation_error", "fields": ["pageSize"] } }`（列出非法参数名）。
- **限流**：同一 `userId` 每 60 秒最多 10 次轨迹查询（默认值，可由服务端配置）；
  超限返回 `429` `{ "error": { "code": "rate_limited", "retryAfterSeconds": <n> } }`，
  并设置响应头 `Retry-After`（秒）。第 1~10 次返回 `200`，第 11 次返回 `429`。
  限流应在分页参数校验之前判定，且超限请求不消耗额外计数。
- 成功：`200`
  ```json
  {
    "userId": "<userId>",
    "items": [ { "eventId": "...", "userId": "...", "eventType": "...", "timestamp": "...", "receivedAt": "..." } ],
    "pagination": { "page": 1, "pageSize": 20, "total": 5, "totalPages": 1, "hasNext": false }
  }
  ```
  - `items` 按 `timestamp` 降序、`eventId` 升序排序。
  - `total` 为该用户全部事件数；`totalPages = total === 0 ? 0 : ceil(total / pageSize)`；
    `hasNext = page * pageSize < total`。
  - 超出末页返回 `200`、`items: []`、`hasNext: false`。

### 2.4 未知路由

- `404` `{ "error": { "code": "not_found" } }`。

## 3. 配置（环境变量）

| 变量 | 默认 | 说明 |
|---|---|---|
| `PORT` | `3000` | 服务端监听端口 |
| `HOST` | `127.0.0.1` | 服务端监听地址 |
| `API_TOKEN` | `dev-token` | Bearer 鉴权令牌（服务端） |
| `DATABASE_PATH` | `server/data/trajectory.sqlite` | SQLite 文件路径 |
| `RATE_LIMIT_MAX` | `10` | 每用户限流窗口内最大请求数 |
| `RATE_LIMIT_WINDOW_MS` | `60000` | 限流窗口（毫秒） |
| `VITE_API_BASE` | `http://localhost:3000` | 前端请求的 API 基地址（构建期注入） |
| `VITE_API_TOKEN` | `dev-token` | 前端携带的 Bearer 令牌（构建期注入） |
| `VITE_PORT` | `5173` | Vite 开发服务器端口 |

## 4. 初始 workspace 的缺口（答题者需补齐）

1. `TODO(idempotency)`：`workspace/server/index.js` 的 `POST /api/events` 当前 `INSERT OR REPLACE` 直接覆盖写入，
   未按 `eventId` 查重，也不会返回 `idempotent: true` / `409`。
2. `TODO(pagination)`：`workspace/server/index.js` 的 `GET /api/trajectory/:userId` 忽略 `page` / `pageSize`，
   一次性返回全部事件，未做参数校验。
3. `TODO(rate-limit)`：轨迹查询没有限流，第 11 次仍返回 `200`。
4. `TODO(frontend)`：`workspace/client/src/App.jsx` 表单与查询按钮只清空错误信息，未发请求、未渲染结果。

页面 `data-testid` 契约（前端联调断言依赖，必须保留）：

- 表单输入：`event-event-id`、`event-user-id`、`event-event-type`、`event-timestamp`、`trajectory-user-id`
- 按钮：`submit-event`、`query-trajectory`
- 展示区：`trajectory-results`（每条结果 `data-testid="trajectory-item"`）、`error-message`

前端行为要求：

- 提交事件：`POST ${VITE_API_BASE}/api/events`，带 `Authorization: Bearer ${VITE_API_TOKEN}` 与
  `Content-Type: application/json`；成功后清空四个输入框。
- 查询轨迹：`GET ${VITE_API_BASE}/api/trajectory/${encodeURIComponent(userId)}`，带同一 Authorization 头；
  将 `items` 渲染到 `trajectory-results`。
- 错误态：接口非 2xx 时在 `error-message` 中展示 HTTP 状态码（如 `401`、`429`）。

## 5. 约束

- 仅使用本地 SQLite 文件，不依赖外部数据库、网络账号或密钥。
- 数据全部为虚构 seed/测试数据，不含真实生产数据、凭证或隐私字段。
- 服务端响应性能阈值（见 `verifier/cases.json`）：中位响应时间 `<= 100ms`（5 轮取中位），
  P95 `<= 300ms`（100 次请求升序第 95 位），错误率 `<= 0%`。