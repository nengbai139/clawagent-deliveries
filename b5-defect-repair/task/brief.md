# 任务说明 · B5 订单中心缺陷修复（Vue 3 + Spring Boot 3 · 困难）

## 场景

「B5 订单中心」是一个前后端分离的小型库存下单应用：

- 后端 `workspace/backend`：Spring Boot 3.2 + MyBatis-Plus 3.5 + Flyway（PostgreSQL 15；本地降级 H2），端口 `8080`，接口前缀 `/api`。
- 前端 `workspace/frontend`：Vue 3.4 + Vite 5 + TypeScript，端口 `5173`，`/api` 由 Vite 代理到后端。
- 种子数据（Flyway `V2__seed_data.sql`，**全部虚构**）：4 个商品，库存分别为 50 / 100 / 20 / 5。

线上一轮促销压测后，运营反馈了以下问题：库存出现**超卖**；库存不足的订单竟然返回「成功」；同一笔订单因重复点击/网络重试被**重复扣库存**；页面显示的库存与后端不一致（失败后甚至出现负库存）；填了超长备注后接口 500 且库存被白白扣掉。

请在 `workspace/` 内修复这些缺陷，使前端、后端与接口契约一致；不要改动任务约定的 HTTP 契约与 `data-testid` 选择器。

## 缺陷现象（初始 workspace）

| 编号 | 现象（可复现） | 初始代码位置 |
|---|---|---|
| D1 | 并发下单超卖：库存 50 的商品，100+ 并发请求各买 1 件全部成功，成功数 > 初始库存 | `backend/.../service/OrderService.java`（先 `selectById` 再 `setStock`，读-改-写无锁） |
| D2 | 下单非原子：备注 201 字符时 `orders.remark VARCHAR(200)` 插入失败返回 500，但库存已经被扣减、也没有订单 | `OrderService.createOrder`（无事务，先改库存后插订单）及未校验 remark 长度 |
| D3 | 响应体缺少 `stockAfter` / `amountCents` / `idempotentReplay` 等契约字段；`POST /api/orders` 一律 HTTP 200 | `backend/.../controller/OrderController.java`、`OrderService` 返回 `null` |
| D4 | 库存不足返回 `200 {"status":"REJECTED"}` 而非 `409 insufficient_stock`，且不返回当前库存 | `OrderService.createOrder` 的 `current < quantity` 分支 + `OrderController.create` |
| D5 | `quantity <= 0` 被接受：`quantity=0` 生成 0 件订单；`quantity=-3` 反而把库存加回去；`quantity` 缺失按 0 处理 | `OrderService.createOrder` 无数量校验 |
| D6 | 幂等缺失：重复提交/重试生成多笔订单重复扣库存；同键不同参数无冲突提示；同键并发直接 500 | `OrderController` 读取了 `Idempotency-Key` 但从未使用；`orders.idempotency_key` 唯一约束只会在插入时炸 500 |
| D7 | 前端乐观更新：点击提交后不等后端返回就把页面库存减掉，失败不回滚；请求无 `Idempotency-Key`、无超时、无重试；提交中可重复点击 | `frontend/src/components/OrderPanel.vue`、`frontend/src/api/order.ts`、`frontend/src/App.vue` |

## 接口契约（修复后的行为，verifier 只按此黑盒断言）

### 读取接口（初始已正确，属回归范围）

- `GET /api/health` → `200 {"status":"UP", ...}`
- `GET /api/products` → `200 {"items":[{id, sku, name, priceCents, stock, updatedAt}]}`，按 id 升序
- `GET /api/products/{id}` → `200 {id, sku, name, priceCents, stock, updatedAt}`；不存在 → `404 {"code":"product_not_found","message":...}`
- `GET /api/orders?productId={id}` → `200 {"items":[{orderId, orderNo, productId, quantity, unitPriceCents, amountCents, status, createdAt}]}`，按 id 升序；`productId` 可省略

### `POST /api/orders`

请求头：`Idempotency-Key` 可选（去首尾空白后 1..64 字符；空串视为未提供；超过 64 字符 → `400 invalid_request`）。

请求体：`{"productId": <long>, "quantity": <int>, "remark": <string|null>}`

校验（先校验，后写库，任何失败都不得改库存/建订单）：

| 条件 | HTTP | 响应体 `code` |
|---|---|---|
| `productId` 缺失/null | 400 | `invalid_request` |
| `quantity` 缺失/null / 非整数 / 不在闭区间 `[1, 999]` | 400 | `invalid_quantity` |
| `remark` 长度 > 200 字符（200 允许，闭区间右侧） | 400 | `invalid_remark` |
| `Idempotency-Key` 长度 > 64 | 400 | `invalid_request` |
| 商品不存在 | 404 | `product_not_found` |
| 库存不足（`stock < quantity`） | 409 | `insufficient_stock`（响应体带 `stockAfter=当前库存`） |
| 同 `Idempotency-Key` + 不同 `productId/quantity/remark` | 409 | `idempotency_conflict` |

成功响应（首次，`201`；verifier 同时接受 `200/201`）：

```json
{
  "orderId": 1,
  "orderNo": "ORD-XXXXXXXXXXXX",
  "productId": 2,
  "quantity": 2,
  "unitPriceCents": 45900,
  "amountCents": 91800,
  "stockAfter": 98,
  "status": "CREATED",
  "idempotentReplay": false
}
```

- `unitPriceCents` = 下单时商品单价；`amountCents` = `unitPriceCents * quantity`；`stockAfter` = 本次扣减后商品库存（必须与 `GET /api/products/{id}` 的 `stock` 一致）。
- **原子性**：库存扣减与订单插入必须在同一事务内；任何一步失败整体回滚。
- **不超卖**：并发请求下成功笔数 ≤ 初始库存，库存绝不能为负；库存不足的请求返回 `409 insufficient_stock`。
- **幂等**：同一 `Idempotency-Key` + 相同 `productId/quantity/remark` 的重放：返回原订单（同一 `orderId`/`orderNo`/`amountCents`），`idempotentReplay: true`，`stockAfter` 为当前库存，**不得再次扣库存或新增订单**；并发同键请求：恰好 1 个 `idempotentReplay:false`，其余为 `true`。

### 前端行为与 `data-testid` 契约（必须保留）

- 商品表：行 `data-testid="product-row-{id}"`，库存单元格 `data-testid="stock-{id}"`（纯整数文本），选择按钮 `data-testid="select-{id}"`。
- 下单面板：`data-testid="order-panel"`、数量输入 `qty-input`、提交按钮 `submit-btn`、消息 `order-message`（文字非空；`data-kind` ∈ `idle|success|error`）。
- 提交必须等待后端响应：成功时 `order-message` 的 `data-kind=success`，页面 `stock-{id}` 必须等于后端最新库存（来自响应 `stockAfter` 或重新拉取 `GET /api/products` 均可）；失败时 `data-kind=error` 且页面库存回到（或保持）后端真实库存，不得乐观扣成负数。
- 提交在途时重复点击只允许产生 **1 次** `POST /api/orders`、1 笔订单。
- 请求超时 ≤ 2000ms；超时 / 网络错误 / 5xx 时用**同一个 `Idempotency-Key`** 重试一次；4xx 不重试；慢响应（3 秒才回）场景下须在 2.7 秒内恢复成功且只产生 1 笔订单。

### 性能口径

`POST /api/orders` 在 10 并发下连续 200 个请求：P95（200 个耗时升序第 190 位，1-indexed）≤ 800ms，错误率（非预期响应数 / 总请求数，预期为成功或 `409 insufficient_stock`）= 0。阈值由 verifier 的 `B5_P95_THRESHOLD_MS` 控制。

## 约束

- 技术栈保持 Java 17 + Spring Boot 3.2 + MyBatis-Plus 3.5 + Flyway；PostgreSQL 与 H2（`application-h2.yml`）两种连接都要能跑。
- 不新增外部服务/中间件（不引入 Redis 等）；不修改种子数据语义；可新增类/方法/迁移脚本（若加迁移须兼容 PostgreSQL 与 H2）。
- 允许任意实现思路（条件 UPDATE、行锁、乐观锁、唯一索引裁决、重新拉取列表……），verifier 只断言上述可观察行为，不检查函数名或 SQL 写法。

## 验收与验证入口

参考解见 `solution/`；verifier 见 `verifier/`（16 项检查：9 项功能/回归 `F01-F09`、4 项浏览器交互 `U01-U04`、2 项并发 `C01-C02`、1 项性能 `P01`）。

```bash
cd verifier && bash run.sh --verify        # 优先 docker compose，Docker 不可用自动降级本机 H2
```

通过输出 `ALL_CHECKS_PASSED`；失败输出 `FAILED_CHECK=<case_id>` 且退出码 1。详细映射见 `verifier/REVIEW.md`。
