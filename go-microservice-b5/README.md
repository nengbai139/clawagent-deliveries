# B5 功能开发 · Go 微服务 · 订单+库存双服务（#09719）

## 任务说明

这是一个 Go 微服务功能开发题。仓库包含：

- `workspace/`：可编译但**功能不完整**的初始工程（含 4 处缺陷）；
- `reference/`：修复全部缺陷的参考解（双服务微服务）；
- `verifier/`：独立验证器（只通过 HTTP 接口与 SQLite 数据状态断言，不绑定实现写法）；
- `migrations/`：参考解迁移脚本的规范副本（各工程内也各有一份）。

你的任务是修复 `workspace/` 的缺陷，使订单服务满足下方 API 契约与迁移契约，
并让 `verifier/verify.sh` 对 `workspace/` 输出 `8 passed, 0 failed`。

## 架构：双服务微服务

| 服务 | 默认监听 | 职责 |
|---|---|---|
| `order_svc` | `127.0.0.1:8080`（`ORDERS_ADDR`） | 订单 CRUD；创建订单前调用库存服务预占库存 |
| `inventory_svc` | `127.0.0.1:8081`（`INVENTORY_ADDR`） | 库存查询/预占 |

**服务间通信**：`order_svc` 创建订单时，通过 `INVENTORY_BASE_URL`（默认 `http://127.0.0.1:8081`）调用 `inventory_svc` 的 `POST /api/v1/inventory/reserve` 预占 1 个 `SKU-DEFAULT` 库存；库存不足返回 `409 insufficient_inventory`，订单创建被拒绝。

## 初始 workspace 的 4 处缺陷

1. **`workspace/internal/httpapi/handler.go`**：创建订单时**没有调用** inventory_svc 预占库存（绕过库存检查）。
2. `workspace/internal/store/order_repo.go`：`CreateOrder` 没有在事务内做 `order_no` 存在性检查，且失败路径不回滚事务、不把唯一约束冲突映射为 `ErrDuplicateOrderNo`。
3. `workspace/migrations/0001_init.up.sql`：`orders.order_no` 缺少 `UNIQUE` 约束。
4. `workspace/migrations/0001_init.down.sql`：空操作，不会删除 `orders` 表。

种子数据：`migrations/seed.sql` 含 5 条**虚构**订单（`ORD-SEED-0001` ~ `ORD-SEED-0005`），另有同构夹具 `internal/testdata/seed_orders.json`；无真实生产数据或凭证。

## 技术栈

- Go 1.22，标准库 `net/http`（Go 1.22 方法/路径路由）、`database/sql`、`log/slog`
- SQLite 3.45.3：`modernc.org/sqlite v1.29.10`（纯 Go 驱动，无需 CGO / 外部数据库服务）
- 无 ORM
- 测试：`go test ./...`；独立 verifier：`bash verifier/verify.sh <workspace|reference>`

## 功能入口与 API 契约

### 订单服务 `order_svc`

1. `POST /api/v1/orders`
   - 请求 JSON：`order_no`（必填，非空，≤64 字符）、`customer_name`（必填，非空）、
     `amount_cents`（必填，整数，`>= 0`，区间 `[0, +∞)`）、`currency`（可选，默认 `CNY`，3 位字母）
   - 成功：`201`，返回订单 JSON：`id, order_no, customer_name, amount_cents, currency, status, created_at`
     （`status="pending"`，`created_at` 为 UTC RFC3339）
   - `order_no` 重复（含并发）：`409`，`{"code":"duplicate_order_no", ...}`，数据库只保留 1 行
   - 库存不足：`409`，`{"code":"insufficient_inventory", ...}`
   - 校验失败：`400`，错误码 `invalid_order_no` / `invalid_customer_name` / `invalid_amount` / `invalid_currency` / `invalid_json`，且不写库
2. `GET /api/v1/orders/{id}`
   - 成功：`200`；不存在：`404` `{"code":"order_not_found", ...}`；非法 id：`400` `{"code":"invalid_order_id", ...}`
3. `GET /healthz` → `200 {"status":"ok"}`

### 库存服务 `inventory_svc`

1. `POST /api/v1/inventory/reserve`
   - 请求：`{"sku":"SKU-DEFAULT","qty":1}`；成功 `200 {"status":"reserved"}`；库存不足 `409 {"code":"insufficient_inventory"}`；未知 SKU `404 {"code":"unknown_sku"}`
2. `GET /api/v1/inventory/{sku}` → `200 {"sku":"SKU-DEFAULT","available":N}`；未知 `404`
3. `GET /healthz` → `200 {"service":"inventory_svc","status":"ok"}`

## 配置（环境变量，改完重启生效）

| 环境变量 | 默认值（回滚值） | 说明 |
|---|---|---|
| `ORDERS_ADDR` | `127.0.0.1:8080` | 订单服务 HTTP 监听地址 |
| `ORDERS_DB_PATH` | `./orders.db` | 订单库 SQLite 文件路径 |
| `ORDERS_BUSY_TIMEOUT_MS` | `5000` | SQLite 锁等待超时（毫秒，正整数） |
| `ORDERS_MAX_OPEN_CONNS` | `8` | 连接池最大连接数（正整数） |
| `INVENTORY_BASE_URL` | `http://127.0.0.1:8081` | 库存服务地址（服务间通信） |
| `INVENTORY_ADDR` | `127.0.0.1:8081` | 库存服务监听地址 |
| `INVENTORY_SKU_STOCK` | `SKU-DEFAULT=10` | 库存初始值（`sku=count` 逗号分隔） |

配置只在 `internal/config/config.go` 中从环境变量读取，业务代码不硬编码端口/路径。

## 运行方式

```bash
# 1) 参考解单测
cd go-microservice-b5/reference
go test ./...

# 2) 启动库存服务（端口 8081）
INVENTORY_ADDR=127.0.0.1:8081 INVENTORY_SKU_STOCK=SKU-DEFAULT=10 go run ./cmd/inventory

# 3) 启动订单服务（先迁移、再种子、再起服务；连库存 8081）
export ORDERS_DB_PATH="$(mktemp -u /tmp/orders-XXXX.db)"
go run ./cmd/migrate up
go run ./cmd/migrate seed
ORDERS_ADDR=127.0.0.1:8080 ORDERS_DB_PATH="$ORDERS_DB_PATH" \
  INVENTORY_BASE_URL=http://127.0.0.1:8081 go run ./cmd/server

# 4) 调接口
curl -sS -X POST http://127.0.0.1:8080/api/v1/orders \
  -H 'Content-Type: application/json' \
  -d '{"order_no":"ORD-2026-0100","customer_name":"虚构客户丁","amount_cents":2599,"currency":"CNY"}'
curl -sS http://127.0.0.1:8080/api/v1/orders/1
curl -sS http://127.0.0.1:8081/api/v1/inventory/SKU-DEFAULT

# 5) 独立 verifier（默认验证 reference；也可验证 workspace）
cd go-microservice-b5/verifier
bash verify.sh reference
bash verify.sh workspace
go test ./...        # verifier 自身的验收测试
```

## Verifier 的 8 条检查

`migration_up`、`migration_down`、`correctness_create_get`、`concurrency_unique_order_no`、`regression_empty_order_no`、`regression_negative_amount`、`error_rate_and_p95`、`inventory_reservation`（服务间通信）。

- 判据：命令退出码、HTTP 状态码/JSON 字段、SQLite 表结构/行状态；不读取实现源码。
- 验收：参考解 `8 passed, 0 failed`（退出码 0）；初始 workspace `0 passed, 8 failed`（退出码非 0）。
- `inventory_reservation` 专门验证服务间通信：库存服务只放 2 个 SKU，前 2 单成功、第 3 单必须 `409 insufficient_inventory`。

## 范围边界

- 不含真实生产数据、真实凭证、外部账号或云资源；所有数据为虚构夹具。
- 不含前端页面；仅本地 Go 运行时与 SQLite 文件库。
- 库存服务为内存实现（演示微服务间通信），不依赖外部缓存/数据库。
