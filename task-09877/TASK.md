# B5 重构迁移题 · 商品与订单：单商品订单 → 规范化订单明细（Vue 3 + Spring Boot 3）

> 所属：订单 #18890 / 选题 09877 · 难度：中等 · 全部数据为虚构测试数据

## 1. 背景与目标

一家小店的后端最初把「商品名称、成交单价、数量」直接冗余在 `orders` 表上（一单只能有一个商品）。
现在需要支持**一单多商品**，并把数据模型迁移为规范化的 `orders` + `order_items`，同时保持已有订单数据不丢失、前端主链路可用。

初始 workspace（`task-09877/workspace/`）是**迁移前**的遗留实现：

- `workspace/backend/`：Spring Boot 3.3.5 + MyBatis + Flyway + H2（MODE=MySQL；也可切 MySQL 8）
  - `ProductController.java` / `ProductService.java` / `OrderMapper.xml` 等只认 `orders` 旧列（`product_id/product_name/unit_price_cents/quantity`）。
  - `workspace/migrations/V1__init.sql` 建立了遗留表结构与 6 条遗留订单快照（其中 `SO-2024-0002`、`SO-2024-0006` 的 `status='NEW'`；`SO-2024-0005` 的成交单价是历史价 1260）。
  - 仅编译运行遗留版本可行；迁移链缺少 `V2__migrate.sql` 与 `V3__seed.sql`。
- `workspace/frontend/`：Vue 3 + Vite，`ProductList.vue` 是单商品下单的遗留页面。

**你的任务**：补齐迁移链、把后端接口与前端组件迁移到新模型，使下面 §2–§4 的契约全部满足，并保证空库可一键迁移、已有订单零丢失。

## 2. 迁移脚本契约（`workspace/migrations/`）

必须新增两个 Flyway 脚本（命名固定）：

### `V2__migrate.sql`（结构迁移 + 数据回填）

1. 新建 `order_items` 表，至少包含列：
   `id`（自增主键）、`order_id`（NOT NULL）、`product_id`（NOT NULL）、`product_name`（NOT NULL）、`unit_price_cents`（NOT NULL）、`quantity`（NOT NULL）、`line_total_cents`（NOT NULL）。
2. 回填：`orders` 中每条遗留订单**恰好生成 1 条** `order_items`，保留历史 `product_id`、`product_name`、`unit_price_cents`、`quantity`、`line_total_cents = 原 orders.total_cents`（**不能**用当前商品价重算历史单价）。
3. 规范化状态：遗留值 `NEW` 改为 `PENDING`。
4. 删除 `orders` 上的遗留列：`product_id`、`product_name`、`unit_price_cents`、`quantity`（迁移完成后 `orders` 不得再有这些列）。
5. 补约束与索引：
   - `orders`：`CHECK (total_cents >= 0)`；`CHECK (status IN ('PENDING','PAID','SHIPPED','CANCELLED'))`。
   - `order_items`：`CHECK (quantity > 0)`、`CHECK (unit_price_cents >= 0)`、`CHECK (line_total_cents >= 0)`；外键 `order_id → orders(id)` 与 `product_id → products(id)`。
   - 索引：`order_items(order_id)`、`order_items(product_id)`、`orders(created_at)`（作为各索引的首列）。

### `V3__seed.sql`（迁移后种子数据）

- 新增 **≥4 个** active 商品：SKU 不得与遗留 `P-001..P-005` 重名，`stock` 在 **20..60** 之间。
- 新增 **≥2 张多明细订单**：每张至少 2 条 `order_items`，`order_no` 不与遗留 `SO-2024-0001..0006` 冲突，且 `total_cents == SUM(line_total_cents)`、`line_total_cents == unit_price_cents * quantity`。
- 全链 `V1 → V2 → V3` 必须在**全新空库**上零手工干预跑通；对同一数据库重启不得重复回填/重复插入。

> 注：`migrations/` 目录在交付包顶层是参考解的完整迁移链；你的提交改的是 `workspace/migrations/`（V1 已在其中）。

## 3. 后端接口契约（`/api`）

所有 JSON 字段为 camelCase；价格单位为「分」（整数）。

### `GET /api/products`

- 200，数组，仅返回 `active = TRUE` 的商品，按 `id` 升序。
- 每项 `{id, sku, name, priceCents, stock, active}`。停售商品 `P-005` 不得出现。

### `GET /api/orders`

- 200，数组，返回全部订单，按 `id` 升序。
- 每个订单：
  ```json
  {
    "id": 1, "orderNo": "SO-2024-0001",
    "customerName": "陈晓", "customerPhone": "13800000001",
    "totalCents": 2560, "status": "PAID", "createdAt": "2024-01-02T10:00:00",
    "items": [
      {"id": 1, "productId": 1, "productName": "陶瓷马克杯",
       "unitPriceCents": 1280, "quantity": 2, "lineTotalCents": 2560}
    ]
  }
  ```
- 订单**顶层不得再出现**遗留扁平字段 `productId`、`productName`、`unitPriceCents`、`quantity`。
- `status ∈ {PENDING, PAID, SHIPPED, CANCELLED}`；`totalCents == SUM(items[].lineTotalCents)`；`lineTotalCents == unitPriceCents * quantity`；`createdAt` 为 ISO-8601 字符串。

### `GET /api/orders/{orderNo}`

- 存在：200，返回上述订单对象（含 `items`）。
- 不存在：404 `{"error":"not_found","message":"..."}`。

### `POST /api/orders`

请求体：
```json
{"customerName":"王小明","customerPhone":"13800000009",
 "items":[{"productId":1,"quantity":2},{"productId":2,"quantity":1}]}
```

- 校验（失败返回 **400**，`{"error":"validation_error","message":"..."}`，且不得产生订单或扣减库存）：
  - `customerName` 非空白，长度 ≤ 64；
  - `customerPhone` 匹配 `^1[3-9]\d{9}$`；
  - `items` 非空且 ≤ 20 行；每行 `productId` 必填、`quantity` 为 1..99 的整数；同一请求内 `productId` 不得重复；
  - 商品必须存在且 `active = TRUE`（不存在/停售同样 400 `validation_error`）。
- 库存不足：**409** `{"error":"insufficient_stock","message":"..."}`。
- 成功：**201**，返回创建的完整订单（含 `items`）：
  - `orderNo` 由服务端生成，匹配 `^SO-[A-Z0-9-]+$` 且唯一；
  - `status` 初始为 `PENDING`；
  - 商品名称、单价、行小计、总额**必须由服务端按数据库当前商品计算**；客户端若额外传入 `unitPriceCents/lineTotalCents/productName/totalCents` 等字段必须被忽略；
  - 库存按各商品数量扣减；**整个下单在一个事务内**：任一行失败（如后续行库存不足）时，订单不落库、先前已扣的库存全部回滚；
  - 并发下不得超卖：库存扣减必须带条件（如 `UPDATE ... WHERE stock >= ?`），最终库存不得为负；同库存的并发请求只能有不超过库存量的成功数。
- 持久化：订单写入 `orders`，明细写入 `order_items`，随后 `GET /api/orders` / `GET /api/orders/{orderNo}` 均可查到。

## 4. 前端契约（`workspace/frontend/src/components/ProductList.vue`）

保留组件路径与文件名；通过 `fetch('/api/orders', ...)` 等标准 REST 调用与后端交互（测试会 mock 全局 `fetch`）。
价格显示格式统一为 `¥` + 两位小数（如 `¥25.60`）。必须提供以下 `data-testid` 且行为符合描述：

| data-testid | 行为 |
|---|---|
| `products-loading` / `products-empty` / `product-list` | 加载中 / 无商品 / 商品列表三态 |
| `product-item-<id>` | 单个商品项，含名称与 `¥` 价格 |
| `qty-input-<id>`、`add-to-cart-<id>` | 选择数量并加入购物车；可连续加入多个不同商品 |
| `cart-empty` / `cart-list` / `cart-item-<productId>` | 购物车空态 / 列表 / 条目 |
| `cart-line-total-<productId>`、`cart-total` | 行小计与合计（`¥xx.xx`），随数量变化 |
| `remove-from-cart-<productId>` | 移除条目并更新合计 |
| `customer-name`、`customer-phone`、`submit-order` | 下单表单与提交按钮 |
| `error-message` / `success-message` | 错误 / 成功提示 |
| `orders-loading` / `orders-empty` / `order-list` / `order-row-<orderNo>` | 订单区三态与订单行 |
| `order-status`、`order-item-<orderNo>-<productId>`、`order-total-<orderNo>` | 状态、明细（含 商品×数量=行小计）、总额 |

提交行为：
- 请求体为 `{customerName, customerPhone, items:[{productId, quantity}]}`（明细只传 `productId` 与 `quantity`，不要传价格/名称）。
- 前端校验：购物车为空、姓名空白、手机号不匹配 `^1[3-9]\d{9}$` 时显示 `error-message`，**不发 POST**。
- 后端返回非 2xx 时显示响应体 `message` 到 `error-message`，**保留购物车**。
- 成功（201）后把返回订单加入订单列表、清空购物车并显示 `success-message`。

## 5. 初始 workspace 与验证

```bash
# 后端（默认内嵌 H2，MODE=MySQL；也可用 docker compose 起 MySQL 8）
cd task-09877/workspace/backend
./mvnw -q -DskipTests package
java -jar target/app.jar --server.port=8080   # Flyway 自动读 ../migrations

# 前端
cd task-09877/workspace/frontend
npm install
npm run dev        # http://127.0.0.1:5173，/api 代理到 127.0.0.1:8080
```

验证器与参考解都在本交付包中：

```bash
cd task-09877/verifier
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
pytest -q test_migration.py test_api.py test_ui.py --tb=short   # 默认 CANDIDATE_IMPL=reference
CANDIDATE_IMPL=workspace pytest -q test_migration.py test_api.py test_ui.py --tb=short  # 初始 workspace：应失败
# 真实 MySQL 8 后端（默认 127.0.0.1:3306，root/root_local_dev；可用 MYSQL_* 覆盖，未就绪时自动 docker compose 拉起）
VERIFIER_DB=mysql CANDIDATE_IMPL=reference pytest -q test_migration.py test_api.py test_ui.py --tb=short
```

- `CANDIDATE_IMPL` 支持 `workspace`（初始）、`reference`（参考解）、`variant`（另一套正确实现，验证器不绑定内部实现）。
- 环境要求：JDK 17+（本机实测 Temurin 21）、Node 18+（实测 v26）、Python 3.11+（实测 3.12）。
- 数据全部为虚构种子数据，无外部账号、无真实凭证；来源与授权见 `LICENSE.md`。

## 6. 验收口径（与 verifier 对应）

1. 完整题目：任务说明（本文件）、初始 workspace、参考解、verifier 齐全。
2. 环境独立启动且稳定复现：空库 Flyway V1→V2→V3、重启幂等（`test_migration.py`）。
3. verifier 独立覆盖功能/回归/正确性/性能交互：迁移结构与数据、API 契约与事务回滚、并发不超卖、UI 组件交互、P95 与错误率（`test_migration.py` / `test_api.py` / `test_ui.py` / `perf_check.py`）。
4. 不完整实现与规避测试不通过、不同正确实现均通过：`CANDIDATE_IMPL=workspace` 大量失败；`reference` 与 `variant` 全过；verifier 只断言公开 HTTP 契约、公开表结构与 `data-testid`，不依赖私有类名/SQL 写法/种子具体值。
5. 来源与授权说明：`LICENSE.md`。
