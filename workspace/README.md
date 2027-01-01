# 任务说明：Go 微服务·重构迁移 —— 把 `membership_svc` 单体拆成 `member_svc` + `billing_svc`

> 难度：中等　｜　技术栈：Go 1.22 + 标准库 `net/http` + `database/sql` + SQLite（纯 Go 驱动 `modernc.org/sqlite`，无需 CGO、无需 `sqlite3` 命令行、无外部服务）
> 所有数据均为虚构种子数据（`fixtures/`），不含任何真实生产数据或个人信息。

## 1. 背景

你接手了一个会员系统的 Go 单体服务 `membership_svc`（就在本目录 `workspace/`）。它只有一个 SQLite 库、一张 `members` 表，
把「会员资料」和「账单」两类字段混在一起；改一次会员状态会同时改两类字段，并且没有任何事务边界。

业务要求把它做一次「重构 + 数据迁移」：拆成两个可以独立启动/部署的微服务——

- `member_svc`：只负责会员资料（`member_profiles` 表）；
- `billing_svc`：只负责账单账户（`billing_accounts` 表）。

旧库结构与种子数据见：

- `fixtures/schema.sql`：旧表 `members` 的 DDL（资料字段 `name/email/phone/status` + 账单字段 `plan_code/balance_cents/billing_status`）；
- `fixtures/seed.sql`：12 条虚构种子数据。

旧单体可以直接跑起来观察基线行为：

```bash
cd workspace
go run ./cmd/server          # 监听 MEMBERSHIP_ADDR，默认 :8080；空库自动用内嵌 schema+seed 初始化
bash -c 'cd workspace && go test ./...'   # 基线单测（其中几条测试显式记录了下面 4 处缺陷）
```

旧单体环境变量：`MEMBERSHIP_ADDR`（默认 `:8080`）、`MEMBERSHIP_DB`（默认 `data/membership.db`）。
旧接口：`GET /healthz`、`GET /api/v1/members[?status=]`、`GET /api/v1/members/{id}`、`PUT /api/v1/members/{id}/status`（body `{"status":"...","billing_status":"..."}`）。

## 2. 重构目标（4 处缺陷，源码里以 `REFACTOR-1..4` 注释标出）

| 编号 | 缺陷 | 现状（初始工程） | 目标（参考解要求） |
|---|---|---|---|
| REFACTOR-1 | 表未拆分 | 单表 `members` 混放资料与账单字段 | `migrate_up.sql` 拆成 `member_profiles` + `billing_accounts` 并迁移数据、删除旧表 |
| REFACTOR-2 | 路由未拆分/未替换 | 只有单体 `/api/v1/members`，无 `/api/v1/billing`，响应混含账单字段 | `member_svc` 的 `/api/v1/members` 落到 `member_profiles`（只含资料字段）；`billing_svc` 新增 `/api/v1/billing/accounts` 独立读写 `billing_accounts` |
| REFACTOR-3 | 双写逻辑未隔离 | 改资料状态与改账单状态是两条独立 `UPDATE`，第二条失败时第一条已落库 | 状态变更的双写（本地 `member_profiles` + 远端 `billing_svc`）必须原子：任一步失败两库均无部分提交 |
| REFACTOR-4 | `UPDATE members SET status` 无事务边界 | 没有 `BeginTx` / `defer Rollback` / `Commit` | 写操作必须在事务内：`BeginTx` → 更新 → 成功才 `Commit`，`defer tx.Rollback()` 兜底 |

## 3. 交付物与目录约定（verifier 按此定位，必须严格遵守）

在你完成重构的候选根目录（即 `workspace/` 本身，或它的副本）下必须存在：

```
<candidate>/
  migrate_up.sql             # 正向迁移脚本
  migrate_down.sql           # 回滚迁移脚本
  member_svc/                # 独立 Go module，入口为 ./cmd/server（package main）
    go.mod
    cmd/server/main.go
  billing_svc/               # 独立 Go module，入口为 ./cmd/server（package main）
    go.mod
    cmd/server/main.go
```

旧单体入口 `cmd/server`、`internal/` 可保留也可删除；verifier 只检查上面四样。
服务内部代码结构（包名、文件划分、DDL 写法）自由；verifier 只断言可观察契约（表/列/数据/HTTP 状态码/JSON 字段/事务结果）。

## 4. 迁移契约

### 4.1 `migrate_up.sql`

- **前置条件**：在一个全新 SQLite 空库文件上先执行 `fixtures/schema.sql` + `fixtures/seed.sql` 得到旧库（只有 `members` 表），再执行 `migrate_up.sql`。
- **执行后必须满足**：
  - `member_profiles` 表存在，至少包含列：`id, member_no, name, email, phone, status, created_at, updated_at`；
  - `billing_accounts` 表存在，至少包含列：`member_id, plan_code, balance_cents, billing_status, created_at, updated_at`；
  - 旧表 `members` 不存在；
  - 数据逐行逐字段一致：`member_profiles.id = members.id` 且资料字段全部来自 `members`；
    `billing_accounts.member_id = members.id` 且账单字段全部来自 `members`（含 `created_at/updated_at`）；
  - `billing_accounts.member_id` 唯一；`billing_accounts.member_id` 都能在 `member_profiles.id` 里找到；
  - 迁移必须从 `members` 表 `SELECT` 数据（**不允许硬编码种子数据**：verifier 会在旧库上叠加随机 token 的哨兵行/扰动行，硬编码必然对不上）；
  - 推荐整个脚本包在 `BEGIN ... COMMIT` 事务里，保证失败时旧库原样保留。
- **说明**：拆库后 `member_profiles` 与 `billing_accounts` 分属两个服务的库，因此不要求、也不应依赖 DB 级跨库外键约束。
- **性能**：20,000 行旧库单次迁移 ≤ 5 秒（verifier 跑 5 轮全新空库取中位数）。

### 4.2 `migrate_down.sql`

- **前置条件**：在已执行 `migrate_up.sql` 的库上执行。
- **执行后必须满足**：
  - 旧表 `members` 重新存在（结构同 `fixtures/schema.sql`），行内容与迁移前**逐字段一致**（含 `id`、`created_at`、`updated_at`）；
  - `member_profiles` 与 `billing_accounts` 被删除；
  - 之后再次执行 `migrate_up.sql` 仍能成功（`up → down → up` 可重复）。

## 5. 服务契约

### 5.1 环境变量

| 服务 | 变量 | 默认值 | 含义 |
|---|---|---|---|
| `member_svc` | `MEMBER_SVC_ADDR` | `:8081` | 监听地址 |
| `member_svc` | `MEMBER_DB` | `data/member.db` | 本服务 SQLite 文件（**只含 `member_profiles` 表**） |
| `member_svc` | `BILLING_BASE_URL` | `http://127.0.0.1:8082` | `billing_svc` 基地址 |
| `billing_svc` | `BILLING_SVC_ADDR` | `:8082` | 监听地址 |
| `billing_svc` | `BILLING_DB` | `data/billing.db` | 本服务 SQLite 文件（**只含 `billing_accounts` 表**） |

> ⚠️ verifier 会把迁移后的库拆成两个独立的库文件分别交给两个服务：`MEMBER_DB` 里**只有** `member_profiles`，
> `BILLING_DB` 里**只有** `billing_accounts`。服务不得假设另一张表在同一个库里，也不得跨库 JOIN。

### 5.2 `member_svc` HTTP 接口

| 方法/路径 | 成功响应 | 说明 |
|---|---|---|
| `GET /healthz` | `200 {"status":"ok"}` | 探活 |
| `GET /api/v1/members[?status=active\|suspended\|closed]` | `200 {"items":[Profile...],"total":N}` | 按 `id` 升序；`status` 参数可选过滤 |
| `GET /api/v1/members/{id}` | `200 Profile` | 未知 id → `404 {"error":"not_found"}` |
| `PUT /api/v1/members/{id}/status` | `200 Profile` | body 见下 |

- `Profile` 字段固定为：`id, member_no, name, email, phone, status, created_at, updated_at`（`phone` 可为 `null`）。
  **不得**包含账单字段 `plan_code` / `balance_cents` / `billing_status`。
- `PUT` 请求体：`{"status":"active|suspended|closed", "billing_status":"current|delinquent|cancelled"}`：
  - `status` 必填且必须是 `active|suspended|closed` 之一；`billing_status` 可选，给出时必须是 `current|delinquent|cancelled` 之一；
    非法值 → `400 {"error":"invalid_input"}`，且**两库都不许发生任何变化**；
  - 未知 id → `404 {"error":"not_found"}`（不得在 billing 侧产生账户）；
  - `billing_status` 给出时：必须在**同一个逻辑事务**里完成「本地 `member_profiles` 更新 + 调 `billing_svc` 的 `PUT /api/v1/billing/accounts/{id}/status`」：
    任一步失败（`billing_svc` 不可达 / 返回 5xx / 其它错误）→ 返回 5xx（如 `502 {"error":"billing_failed"}`），
    且 `member_profiles` 回滚不变（**两库均无部分提交**）；
  - `billing_status` 省略 → 只更新本地 `status`，不调用 `billing_svc`。

### 5.3 `billing_svc` HTTP 接口

| 方法/路径 | 成功响应 | 说明 |
|---|---|---|
| `GET /healthz` | `200 {"status":"ok"}` | 探活 |
| `GET /api/v1/billing/accounts[?billing_status=current\|delinquent\|cancelled]` | `200 {"items":[Account...],"total":N}` | 按 `member_id` 升序 |
| `GET /api/v1/billing/accounts/{member_id}` | `200 Account` | 未知 → `404 {"error":"not_found"}` |
| `PUT /api/v1/billing/accounts/{member_id}/status` | `200 Account` | body `{"billing_status":"..."}`；非法 → `400 invalid_input`；未知 → `404 not_found` |

- `Account` 字段固定为：`member_id, plan_code, balance_cents, billing_status, created_at, updated_at`。
  **不得**包含资料字段 `member_no` / `name` / `email` / `phone`。
- 写操作必须走显式事务（`BeginTx` + `defer Rollback` + 显式 `Commit`）。

### 5.4 未迁移库与错误响应

- 当服务所连的库里没有对应的新表（例如只有旧表 `members`）时：
  - `/healthz` 仍返回 `200`；
  - 其余业务接口一律返回 `404 {"error":"not_migrated"}`。
- 统一错误响应：`{"error":"<code>","message":"<可选说明>"}`，常见 code：`not_found`、`not_migrated`、`invalid_input`、`invalid_id`、`invalid_json`、`billing_failed`、`internal_error`。

### 5.5 稳定性口径

- 两个服务在「全新库 + 全新端口」下连续启动 3 轮，每轮须 5 秒内 `/healthz` 返回 200，并能响应 `SIGTERM` 干净退出；
- 4 并发 × 100 个混合请求（列表 / 单条 / 账单 / `PUT` 状态）：首轮 5xx 响应占比 ≤ 5%，5xx 最多重试 3 次后不允许失败；非 5xx 的 4xx 视为失败。

## 6. 硬性约束

- 不引入外部服务/集群；依赖仅限 Go 1.22 标准库 + 纯 Go SQLite 驱动 `modernc.org/sqlite`（已在 `go.mod`/`go.sum` 锁定），无 CGO；不依赖 `sqlite3` 命令行。
- 不能用硬编码数据冒充迁移或接口返回（verifier 用随机扰动旧库 + 随机哨兵行验证）。
- 不要修改 `verifier/` 下的夹具（verifier 使用自己维护的可信副本）。

## 7. 验收标准（verifier 逐条判定）

| # | 验收点 | 判定 |
|---|---|---|
| 1 | `migrate_up.sql` 迁移正确 | 空库 up 后两新表存在、旧表 `members` 不存在、行数与字段逐行一致（含随机哨兵）、唯一性与引用完整、`integrity_check=ok` |
| 2 | `migrate_down.sql` 回滚正确 | down 后旧表回来且逐字段一致、新表删除、`up→down→up` 可重复 |
| 3 | 双写事务原子性 | 成功双写两库一致；billing 不可达/返回 500/拒绝非法值、member 非法值、未知会员等场景两库均无部分提交 |
| 4 | 路由契约与数据隔离 | 两个服务接口、过滤、404、未迁移 `404 not_migrated`、资料/账单字段互不混入、与旧库逐行一致 |
| 5 | 性能与稳定 | 20,000 行迁移 5 轮中位耗时 ≤ 5 秒；3 轮启动稳定；100 请求首轮 5xx ≤ 5% 且重试后零失败 |

## 8. 本地自测

```bash
# 初始单体的基线单测（验证 4 处缺陷现状）
cd workspace && go test ./...

# verifier：对参考解应 8 PASS / ALL CHECKS PASSED；对 workspace 应判失败（CHECK 5 证明这一点）
cd verifier && bash verify.sh
```

verifier 位于仓库的 `verifier/` 目录（评测时不发给做题者；`reference/` 为参考解，同样不随题发放）。
