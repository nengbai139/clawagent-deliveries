# B5 功能开发 · Go 微服务 · 订单服务（#09719）

## 任务说明

这是一个 Go 微服务功能开发题。仓库包含：

- `workspace/`：可编译但**功能不完整**的初始工程（含 3 处缺陷）；
- `reference/`：修复全部缺陷的参考解；
- `verifier/`：独立验证器（只通过 HTTP 接口与 SQLite 数据状态断言，不绑定实现写法）；
- `migrations/`：参考解迁移脚本的规范副本（各工程内也各有一份）。

你的任务是修复 `workspace/` 的缺陷，使订单服务满足下方 API 契约与迁移契约，
并让 `verifier/verify.sh` 对 `workspace/` 输出 `7 passed, 0 failed`。

初始 workspace 的 3 处缺陷：

1. `workspace/internal/store/order_repo.go`：`CreateOrder` 没有在事务内做 `order_no`
   存在性检查，且失败路径不回滚事务、不把唯一约束冲突映射为 `ErrDuplicateOrderNo`。
2. `workspace/migrations/0001_init.up.sql`：`orders.order_no` 缺少 `UNIQUE` 约束。
3. `workspace/migrations/0001_init.down.sql`：空操作，不会删除 `orders` 表。

种子数据：`migrations/seed.sql` 含 5 条**虚构**订单（`ORD-SEED-0001` ~ `ORD-SEED-0005`），
另有同构夹具 `internal/testdata/seed_orders.json`；无真实生产数据或凭证。

## 技术栈

- Go 1.22，标准库 `net/http`（Go 1.22 方法/路径路由）、`database/sql`、`log/slog`
- SQLite 3.45.3：`modernc.org/sqlite v1.29.10`（纯 Go 驱动，无需 CGO / 外部数据库服务）
- 无 ORM
- 测试：`go test ./...`；独立 verifier：`bash verifier/verify.sh <workspace|reference>`

## 功能入口与 API 契约

1. `POST /api/v1/orders`
   - 请求 JSON：`order_no`（必填，非空，≤64 字符）、`customer_name`（必填，非空）、
     `amount_cents`（必填，整数，`>= 0`，区间 `[0, +∞)`）、`currency`（可选，默认 `CNY`，3 位字母）
   - 成功：`201`，返回订单 JSON：`id, order_no, customer_name, amount_cents, currency, status, created_at`
     （`status="pending"`，`created_at` 为 UTC RFC3339）
   - `order_no` 重复（含并发）：`409`，`{"code":"duplicate_order_no", ...}`，数据库只保留 1 行
   - 校验失败：`400`，错误码 `invalid_order_no` / `invalid_customer_name` /
     `invalid_amount` / `invalid_currency` / `invalid_json`，且不写库
2. `GET /api/v1/orders/{id}`
   - 成功：`200`，字段与创建返回一致；不存在：`404`，`{"code":"order_not_found", ...}`；
     非法 id：`400`，`{"code":"invalid_order_id", ...}`
3. `internal/store/order_repo.go`：事务边界、存在性检查、错误映射与并发安全
4. `migrations/0001_init.up.sql` / `0001_init.down.sql`：空库 up 建表并保证
   `order_no` 唯一；空库 up 后 down 不残留任何用户表
5. `GET /healthz`：`200 {"status":"ok"}`

## 数据库表

```sql
CREATE TABLE orders (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no      TEXT    NOT NULL,
    customer_name TEXT    NOT NULL,
    amount_cents  INTEGER NOT NULL CHECK (amount_cents >= 0),
    currency      TEXT    NOT NULL DEFAULT 'CNY',
    status        TEXT    NOT NULL DEFAULT 'pending',
    created_at    TEXT    NOT NULL
);
-- 参考解另有：
CREATE UNIQUE INDEX ux_orders_order_no ON orders(order_no);
```

## 配置（环境变量，改完重启生效）

| 环境变量 | 默认值（回滚值） | 说明 |
|---|---|---|
| `ORDERS_ADDR` | `127.0.0.1:8080` | HTTP 监听地址 |
| `ORDERS_DB_PATH` | `./orders.db` | SQLite 数据库文件路径 |
| `ORDERS_BUSY_TIMEOUT_MS` | `5000` | SQLite 锁等待超时（毫秒，正整数） |
| `ORDERS_MAX_OPEN_CONNS` | `8` | 连接池最大连接数（正整数） |

配置只在 `internal/config/config.go` 中从环境变量读取，业务代码不硬编码端口/路径。

## 运行方式

```bash
# 1) 参考解单测
cd go-microservice-b5/reference
go test ./...

# 2) 启动参考解（先迁移、再种子、再起服务；端口 8080 与 README 示例一致）
export ORDERS_DB_PATH="$(mktemp -u /tmp/orders-XXXX.db)"
go run ./cmd/migrate up
go run ./cmd/migrate seed
ORDERS_ADDR=127.0.0.1:8080 ORDERS_DB_PATH="$ORDERS_DB_PATH" go run ./cmd/server

# 3) 调接口
curl -sS -X POST http://127.0.0.1:8080/api/v1/orders \
  -H 'Content-Type: application/json' \
  -d '{"order_no":"ORD-2026-0100","customer_name":"虚构客户丁","amount_cents":2599,"currency":"CNY"}'
curl -sS http://127.0.0.1:8080/api/v1/orders/1

# 4) 独立 verifier（默认验证 reference；也可验证 workspace）
cd go-microservice-b5/verifier
bash verify.sh reference
bash verify.sh workspace
go test ./...        # verifier 自身的验收测试
```

## Verifier 的 7 条检查

`migration_up`、`migration_down`、`correctness_create_get`、
`concurrency_unique_order_no`、`regression_empty_order_no`、
`regression_negative_amount`、`error_rate_and_p95`。

- 判据：命令退出码、HTTP 状态码/JSON 字段、SQLite 表结构/行状态；不读取实现源码。
- 口径：每轮 5 次取中位数；P95 = 100 次请求耗时升序第 95 个；错误率 = 非 2xx / 总请求；
  单请求超时 2s，p95 阈值 1000ms；金额边界为左闭右开 `[0, +∞)`。
- 验收：参考解 `7 passed, 0 failed`（退出码 0）；初始 workspace `0 passed, 7 failed`（退出码非 0）。

## 范围边界

- 不含真实生产数据、真实凭证、外部账号或云资源；所有数据为虚构夹具。
- 不含前端页面；仅本地 Go 运行时与 SQLite 文件库。

## 来源与授权

见 `SOURCES.md`（逐文件来源）与 `LICENSE.md`（MIT，允许 AI 训练与改写）。
