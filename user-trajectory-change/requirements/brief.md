# 需求说明（brief）

## 1. 背景与初始 workspace

这是一个「用户轨迹采集」演示应用，由 React 前端（`workspace/client`）与 Node/Express 后端（`workspace/server`）组成。
后端用内存 `TrajectoryStore` 保存三条虚构轨迹（`traj-001`、`traj-002`、`traj-003`），种子定义见 `workspace/server/seed.js`：

| id | userId | points | mask | 说明 |
|---|---|---|---|---|
| `traj-001` | `user-1001` | `0,0 12,8 25,19 37,30 50,40 62,51 75,63 88,74 100,85` | `1` | 普通记录，开启掩码时需掩码 |
| `traj-002` | `user-2002` | `1,1 2,2 3,3 4,4 5,5 6,6 7,7 8,8 9,9 10,10 11,11 12,12` | `0` | 普通记录，不掩码 |
| `traj-003` | `user-3003` | `5,5 15,15 25,25 35,35 45,45` | `"legacy"` | 历史记录，`mask` 非 0/1，保持原值 |

每条记录还带有内部字段 `rawPayload`（设备与 GPS 状态），仅供采集端内部使用，**不得出现在接口响应中**。

初始实现已具备：

- `GET /api/trajectory/rule`：返回当前规则（默认 `{ "truncate": 30, "mask": 0 }`）。
- `PATCH /api/trajectory/rule`：目前只保存 `truncate`，无校验、忽略 `mask`。
- `GET /api/trajectory/:id`：直接返回整条记录（含 `rawPayload`，未截断、未掩码）。
- React 前端可以展示 `GET /api/trajectory/:id` 的结果。

## 2. 两轮需求变更

### 变更 1：轨迹点按字符截断

- 规则对象新增字段 `truncate`（已有默认值 `30`，可经 `PATCH /api/trajectory/rule` 修改，**无需重启**）。
- `GET /api/trajectory/:id` 返回的 `points` 必须截断为前 `truncate` 个字符：
  - **按字符计数，空格也计入字符**（例如 `truncate=4` 时 `"0,0 "`）；
  - `truncate=0` 返回空字符串 `""`；
  - `truncate` 大于原串长度时返回原串；
  - 截断规则对全部记录生效（包括历史记录），不修改存储中的原始记录。
- `PATCH /api/trajectory/rule` 校验 `truncate` 为 `[0, 200]` 范围内的整数；非法值返回 HTTP `400` 与 `{ "error": "invalid_truncate" }`，且**不修改**现有规则。

### 变更 2：用户标识掩码与内部字段隐藏

- 规则对象新增 `mask` 字段，合法值为 `0` 或 `1`（默认 `0`），经 `PATCH /api/trajectory/rule` 修改后实时生效。
- 当且仅当 `rule.mask === 1` 且记录自身的 `record.mask === 1` 时，响应中的 `userId` 做掩码：
  - 保留前 2 个字符与后 2 个字符，中间等长替换为 `*`（如 `user-1001` → `us*****01`）；
  - 长度 ≤ 4 时全部替换为 `*`。
- 当 `record.mask` 为 `0` 时不掩码；当 `record.mask` 为非 0/1 的历史值（如 `"legacy"`）时，**原值原样保留在响应的 `mask` 字段中，不做掩码、不抛错**。
- `PATCH /api/trajectory/rule` 校验 `mask` 只能为数字 `0` 或 `1`；非法值返回 HTTP `400` 与 `{ "error": "invalid_mask" }`，且不修改现有规则。
- 响应中必须隐藏内部字段 `rawPayload`（不得出现该 key，也不得泄露其内容）。
- 规则更新只影响响应计算：**不回写、不新增、不补造**任何记录；切换规则后切回，原始记录结果必须与之前一致。

## 3. 接口契约汇总

| 方法与路径 | 请求 | 成功响应 | 错误响应 |
|---|---|---|---|
| `GET /api/trajectory/rule` | — | `200 { "truncate": int, "mask": 0\|1 }` | — |
| `PATCH /api/trajectory/rule` | JSON，可只含 `truncate`、只含 `mask` 或两者 | `200 { "truncate": int, "mask": 0\|1 }` | `400 { "error": "invalid_request" \| "invalid_truncate" \| "invalid_mask" }` |
| `GET /api/trajectory/:id` | `id` 匹配 `^traj-\d{3}$` | `200 { "id", "userId", "points", "mask", "createdAt" }` | 非法 id：`400 { "error": "invalid_id" }`；不存在：`404 { "error": "not_found" }` |

补充约定：

- `PATCH` 请求体必须是对象且至少包含 `truncate` 或 `mask` 之一，否则 `400 { "error": "invalid_request" }`；多字段请求先全部校验再一次性写入（原子性）。
- 只更新单个字段时，另一个字段保持当前值不变（兼容旧的前端只传 `truncate`）。
- 合法 JSON 之外的非法 JSON 返回 `400 { "error": "invalid_json" }`（不返回 HTML）。
- 前端应能展示截断/掩码后的结果，并能切换轨迹、修改规则后实时刷新；空数据展示空态，请求失败展示错误态。

## 4. 约束

- 仅使用 Node 18+、npm 9+、React 18、Express 4、supertest（verifier）；不依赖任何外部账号、数据库或网络服务。
- 数据全部为虚构，不得改写 `requirements/brief.md` 约定的种子语义。
- verifier 只通过 HTTP 接口行为与响应结构断言，不检查私有实现名或内部存储结构；不同正确实现均应通过。
