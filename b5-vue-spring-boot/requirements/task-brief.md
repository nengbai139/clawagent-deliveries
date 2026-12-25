# 任务说明：仓间调拨单工作台（Vue 3 + Spring Boot 3）

## 1. 背景与目标

某零售企业有三个区域仓（上海、北京、广州），日常需要在仓间调拨商品。仓库管理员在
「调拨单工作台」创建调拨单、维护明细、提交审批；审批人复核后通过或驳回；只有审批通过后，
库存才真正从调出仓扣减并转入调入仓。调拨单存在草稿、待审批、已通过、已驳回、已取消
五种状态，并且必须满足以下业务约束：

- 提交审批时**预占**调出仓库存（`reserved += quantity`），可用量 = `quantity - reserved`；
- 审批通过时把预占转为实际调拨（调出仓 `quantity -= quantity, reserved -= quantity`，
  调入仓 `quantity += quantity`）；
- 驳回或取消待审批单时释放预占；
- 审批人不能与创建人相同（四眼原则）；
- 草稿编辑采用乐观锁（`version`），并发编辑只有一个成功；
- 高并发下不能超卖、不能重复审批、不能出现部分预占；
- 页面操作必须与后端实时联动，并正确展示后端返回的错误码与提示。

初始 workspace（`workspace/`）已经提供：数据模型、Repository、H2 内存库与固定种子数据、
查询类接口（列表/筛选/分页、详情、汇总、库存、仓库/商品字典）以及只读版前端页面。
**待实现**的是服务端命令类接口和前端交互功能；实现时必须保留既有查询能力不回归。

## 2. 技术栈与版本

| 项 | 版本 / 说明 |
|---|---|
| JDK | 17（源码/目标版本 17；JDK 21 亦可运行） |
| 构建 | Maven 3.9+（仓库自带 `mvnw` / `mvnw.cmd`，下载 Maven 3.9.9） |
| 后端 | Spring Boot 3.2.5，Spring Web，Spring Data JPA，Bean Validation |
| 数据库 | H2 内存数据库（`jdbc:h2:mem:transfer`），每次启动重建并由种子脚本灌数 |
| 前端 | Vue 3.4 + Vite 5（Node.js 18+，本机实测 26.13.1） |
| 测试 | 后端以 HTTP 黑盒断言为主；前端 Vitest 2.1 + @vue/test-utils + jsdom |

## 3. 初始 workspace 已有能力（必须保留）

后端（`workspace/backend/`）：

- 实体：`Warehouse`、`Product`、`Inventory`、`TransferOrder`、`TransferOrderItem`
- 种子数据：`SeedDataRunner`（见 §4）
- 查询接口（**已实现，不得回归**）：
  - `GET /api/health`
  - `GET /api/warehouses`、`GET /api/products`
  - `GET /api/orders`（状态 / 仓库 / 关键字筛选，分页，按 id 倒序）
  - `GET /api/orders/{id}`
  - `GET /api/dashboard/summary`
  - `GET /api/inventory`（仓库筛选、`lowStockOnly`）
- 统一错误结构（见 §6）

前端（`workspace/frontend/`）：

- 只读页面骨架：汇总卡片、筛选栏、调拨单列表、分页、库存表。
- 已实现列表点击选择等基础占位，**缺少**新建/编辑表单、详情面板、提交/审批/驳回/取消
  操作与错误提示交互。

待实现（后端 `TransferOrderService` 中 `create/update/submit/approve/reject/cancel`
当前返回 `501 NOT_IMPLEMENTED`）：

| 方法 | 路径 | 行为 |
|---|---|---|
| POST | `/api/orders` | 新建草稿（201） |
| PUT | `/api/orders/{id}` | 编辑草稿（乐观锁） |
| POST | `/api/orders/{id}/submit` | 提交审批并预占库存 |
| POST | `/api/orders/{id}/approve` | 审批通过并完成调拨 |
| POST | `/api/orders/{id}/reject` | 驳回并释放预占 |
| POST | `/api/orders/{id}/cancel` | 取消草稿/待审批并（如需要）释放预占 |

## 4. 业务模型与固定种子数据

仓库（id 固定）：`1 = WH-SH 上海中心仓`、`2 = WH-BJ 北京仓库`、`3 = WH-GZ 广州仓库`。

商品：

| id | sku | 名称 | 单位 | 单价 |
|---|---|---|---|---|
| 1 | SKU-1001 | 机械键盘 | 把 | 299.00 |
| 2 | SKU-1002 | 无线鼠标 | 个 | 129.00 |
| 3 | SKU-1003 | 27寸显示器 | 台 | 1299.00 |
| 4 | SKU-1004 | Type-C 扩展坞 | 个 | 399.00 |
| 5 | SKU-1005 | 移动硬盘 | 块 | 599.00 |

库存（每个「仓库 × 商品」组合共 15 行都存在，含 0 库存行）：

| 仓库 | SKU-1001 | SKU-1002 | SKU-1003 | SKU-1004 | SKU-1005 |
|---|---|---|---|---|---|
| WH-SH | 120 | 300 | 40 | 80 | 60 |
| WH-BJ | 50 | 20（预占 10） | 15 | 0 | 120 |
| WH-GZ | 10 | 45 | 25 | 60 | 10 |

合计在库数量 = **955**；低库存阈值默认 **10**（`available < 10` 视为低库存，种子下仅
WH-BJ / SKU-1004 命中，`lowStockCount = 1`）。

种子调拨单（id 1..5，单号 `TR-000001` .. `TR-000005`，版本均为 0）：

| id | 单号 | 调出→调入 | 状态 | 创建人 | 审批人 | 明细 | 说明 |
|---|---|---|---|---|---|---|---|
| 1 | TR-000001 | SH→BJ | DRAFT | alice | - | P1×10, P2×20 | 草稿 |
| 2 | TR-000002 | BJ→GZ | PENDING | bob | - | P2×10 | 已预占 WH-BJ/SKU-1002 的 10 |
| 3 | TR-000003 | SH→GZ | APPROVED | carol | dave | P3×5 | 已完成调拨 |
| 4 | TR-000004 | GZ→SH | REJECTED | bob | alice | P5×3 | 驳回原因「预算未批」 |
| 5 | TR-000005 | SH→BJ | CANCELLED | alice | - | P4×5 | 已取消 |

业务数据全部为虚构的测试夹具（fixture），不含真实生产数据、凭证或个人隐私。

## 5. 状态机与业务规则

```
DRAFT --submit--> PENDING --approve--> APPROVED
  |                 |--reject--> REJECTED
  |--cancel--> CANCELLED
  |--cancel--> CANCELLED (release reservation)
```

状态流转规则：

1. 新建订单为 `DRAFT`，服务端生成 `TR-` + 6 位递增序号（种子后首单为 `TR-000006`）。
2. 仅 `DRAFT` 可编辑/提交；仅 `PENDING` 可通过/驳回；`DRAFT` 与 `PENDING` 可取消；
   其余跃迁返回 `409 INVALID_STATUS_TRANSITION`。
3. 提交时按明细逐行检查调出仓 `available >= quantity`，任一不足则整单失败
   `409 INSUFFICIENT_STOCK`，且不得留下任何部分预占（事务原子 / 全有或全无）。
4. 审批人不能与创建人相同，否则 `403 SAME_APPROVER_NOT_ALLOWED`（通过和驳回同样适用）。
5. 通过后库存调拨必须只发生一次；并发重复审批仅一个成功，其余 `409`。
6. 驳回必须提供非空 `reason`（≤500 字符）；驳回、取消待审批单要释放预占。
7. 编辑草稿必须携带当前 `version`；版本不一致返回 `409 VERSION_CONFLICT`，
   成功后 `version` 递增 1。提交/审批/驳回/取消成功后 `version` 同样递增 1。
8. 并发提交不能超卖：两个订单竞争同一库存行时，只有一个预占成功，另一个
   `409 INSUFFICIENT_STOCK`。
9. 任何操作都不得改变系统总在库数量（调拨只在仓库间移动；预占不改变 `quantity`）。

校验规则（新建/编辑）：

- `fromWarehouseId`、`toWarehouseId` 必填；两者相同返回 `400 SAME_WAREHOUSE`；
- `createdBy` 必填（trim 后 1..64 字符）；
- `items` 必填、1..50 行；每行 `productId` 必填且不可重复；`quantity` 为 1..100000 的整数；
- 仓库不存在 → `404 WAREHOUSE_NOT_FOUND`；商品不存在 → `404 PRODUCT_NOT_FOUND`；
- 以上结构校验错误统一 `400 VALIDATION_ERROR`，`details` 为字符串数组，逐条说明原因。
- 列表参数 `status` 非法 → `400 INVALID_STATUS`；`page < 0` 或 `size` 不在 1..100 →
  `400 VALIDATION_ERROR`。

## 6. HTTP 接口契约

统一错误响应体（所有非 2xx）：

```json
{
  "code": "INSUFFICIENT_STOCK",
  "message": "Insufficient available stock for transfer",
  "details": ["productId=1 warehouseId=3 available=10 required=999"],
  "timestamp": "2026-01-01T00:00:00Z"
}
```

错误码与 HTTP 状态：

| HTTP | code | 触发条件 |
|---|---|---|
| 400 | `VALIDATION_ERROR` | 字段/参数校验失败、请求体缺失或非法 JSON |
| 400 | `SAME_WAREHOUSE` | 调出仓与调入仓相同 |
| 400 | `INVALID_STATUS` | 列表 `status` 参数非法 |
| 403 | `SAME_APPROVER_NOT_ALLOWED` | 审批人 == 创建人 |
| 404 | `ORDER_NOT_FOUND` / `WAREHOUSE_NOT_FOUND` / `PRODUCT_NOT_FOUND` / `NOT_FOUND` | 资源或路由不存在 |
| 409 | `INVALID_STATUS_TRANSITION` | 当前状态不允许该操作 |
| 409 | `VERSION_CONFLICT` | 编辑草稿时 `version` 过期 |
| 409 | `INSUFFICIENT_STOCK` | 提交时调出仓可用库存不足 |
| 409 | `INVENTORY_INCONSISTENT` | 预占与库存不一致（正常不应出现） |

### 6.1 查询接口（既有能力）

`GET /api/orders?status=&warehouseId=&keyword=&page=0&size=10`

- `status`：`DRAFT|PENDING|APPROVED|REJECTED|CANCELLED`（大小写不敏感，空为全部）；
- `warehouseId`：匹配调出仓或调入仓；
- `keyword`：单号或创建人子串，大小写不敏感；
- 排序固定 `id DESC`；默认 `page=0, size=10`（`size` 最大 100）；
- 响应：`{content:[OrderSummary], page, size, totalElements, totalPages}`。

`GET /api/orders/{id}` → `OrderDetail`。

`OrderSummary` 字段：`id, orderNo, status, fromWarehouse{id,code,name},
toWarehouse{id,code,name}, itemCount, totalQuantity, createdBy, approvedBy, rejectReason,
createdAt, updatedAt, version`。

`OrderDetail` 额外含 `items: [{productId, sku, productName, unit, unitPrice, quantity}]`，
明细按 `productId` 升序。

`GET /api/inventory?warehouseId=&lowStockOnly=false` →
`{items:[{warehouseId, warehouseCode, warehouseName, productId, sku, productName, unit,
quantity, reserved, available, lowStock}], total, lowStockThreshold, lowStockCount}`，
按 `warehouseId, productId` 升序；`lowStockCount` 统计仓库筛选范围内的低库存行。

`GET /api/dashboard/summary` → `{totalOrders, countsByStatus{DRAFT,PENDING,APPROVED,
REJECTED,CANCELLED}, totalStockQuantity, lowStockThreshold, lowStockCount}`。

`GET /api/warehouses`、`GET /api/products` 分别返回字典数组；`GET /api/health` 返回
`{"status":"UP"}`。

### 6.2 命令接口（待实现）

`POST /api/orders`，请求：

```json
{"fromWarehouseId":1,"toWarehouseId":2,"createdBy":"tester",
 "items":[{"productId":1,"quantity":5},{"productId":2,"quantity":3}]}
```

成功返回 `201` + `OrderDetail`（`status=DRAFT`, `version=0`）。

`PUT /api/orders/{id}`，请求同上并必须带 `version`；成功 `200` + `OrderDetail`（`version+1`）。

`POST /api/orders/{id}/submit`（无请求体）→ `200` + `OrderDetail`（`PENDING`）。

`POST /api/orders/{id}/approve`，请求 `{"approvedBy":"alice"}` → `200` + `OrderDetail`
（`APPROVED`，写 `approvedBy`）。

`POST /api/orders/{id}/reject`，请求 `{"approvedBy":"bob","reason":"计划调整"}` →
`200` + `OrderDetail`（`REJECTED`，写 `approvedBy` 与 `rejectReason`）。

`POST /api/orders/{id}/cancel`（无请求体）→ `200` + `OrderDetail`（`CANCELLED`）。

约定：时间字段为 ISO-8601 UTC 字符串（如 `2026-01-10T09:00:00Z`）；`itemCount` 为明细行数；
`totalQuantity` 为明细数量之和；成功后 `updatedAt` 更新、`version` 递增。

## 7. 前端界面契约

单页工作台需包含以下区块与交互；为保证验收可对号入座，关键元素必须带指定
`data-testid`（这是评测契约，不是实现细节）：

| 区域 | 要求 | data-testid |
|---|---|---|
| 汇总卡片 | 全部订单 / 草稿 / 待审批 / 已通过 / 低库存项 | `summary-total-orders` `summary-draft` `summary-pending` `summary-approved` `summary-low-stock` |
| 筛选栏 | 状态 select、仓库 select、关键字 input、查询、重置 | `filter-status` `filter-warehouse` `filter-keyword` `filter-submit` `filter-reset` |
| 列表 | 每行显示单号/状态/调出→调入/明细数/总量/创建人/更新时间；状态元素文本为状态名；点击行查看详情；每页 5 条 | `order-row`（含 `data-order-id`, `data-order-no`）、行内 `order-status` |
| 分页 | 上一页/下一页按钮、页码信息 `N 条 · 第 x / y 页` | `pagination-prev` `pagination-next` `pagination-info` |
| 新建按钮 | 打开创建表单 | `create-order` |
| 创建/编辑表单 | 调出/调入仓库、创建人、动态明细行（可增删）、保存；编辑时显示版本 | `order-form` `form-from` `form-to` `form-created-by` `form-item` `item-product-{i}` `item-qty-{i}` `remove-item-{i}` `add-item` `form-submit` `form-cancel` `form-version`；表单校验失败在 `form-error` 展示后端 `code` |
| 详情面板 | 单号/状态/版本/路径/创建人/审批人/总量/明细（按商品）/驳回原因；按状态展示可用操作 | `order-detail` `detail-order-no` `detail-status` `detail-version` `detail-route` `detail-created-by` `detail-approved-by` `detail-total-quantity` `detail-item` `detail-qty-{productId}` `detail-reject-reason` `detail-close` |
| 操作区 | `DRAFT`：编辑、提交、取消；`PENDING`：审批人+通过、审批人+驳回原因+驳回、取消；终态无操作按钮 | `action-edit` `action-submit` `action-approve` `action-reject` `action-cancel` `action-approver` `action-reject-reason` |
| 错误条 | 展示后端错误的 `code`、`message`、`details`；操作成功后清除 | `error-banner` |
| 库存面板 | 仓库筛选、刷新、低库存计数、每个库存行含在库/预占/可用及低库存标记 | `inventory-panel` `inventory-warehouse` `inventory-refresh` `inventory-low-stock-count` `inventory-row`（含 `data-warehouse-id`, `data-product-id`, `data-quantity`, `data-reserved`, `data-available`）、低库存标记 `low-stock-row` |

交互要求：

- 首次加载拉取字典、汇总、订单第 1 页（每页 5 条）和全部库存；
- 筛选/重置回到第 1 页并请求后端（禁止前端假筛或硬编码）；
- 新建/编辑成功后关闭表单、自动打开该单详情，并刷新列表、汇总、库存；
- 提交/审批/驳回/取消成功后刷新详情、列表、汇总、库存；失败时保留详情、显示错误条；
- 审批/驳回成功后清空审批人输入。

## 8. 验收标准（本题 verifier 判定依据）

| # | 验收标准 | verifier 对号入座 |
|---|---|---|
| T1 | 命令接口完整：新建/编辑/提交/审批/驳回/取消均按 §6.2 返回正确状态码与字段 | `verifier/assertions.http`（77 用例） |
| T2 | 状态机与错误码：非法跃迁 409、同人审批 403、缺参/重复商品/同仓 400、未知资源 404 | `assertions.http` + `regression.spec.js::状态机回归` / `输入校验与乐观锁回归` |
| T3 | 库存语义：提交预占、通过调拨、驳回/取消释放、总量守恒 955、原子回滚不部分预占 | `assertions.http` + `regression.spec.js::多行明细部分缺货时整单回滚` |
| T4 | 并发正确性：8 并发审批仅 1 成功且只调拨一次；并发提交不超卖 | `regression.spec.js::并发审批` / `并发提交` |
| T5 | 乐观锁：过期 `version` 编辑 409，成功后版本递增 | `assertions.http` + `regression.spec.js::输入校验与乐观锁回归` |
| T6 | 既有查询能力不回归：列表分页/筛选/详情/汇总/库存 | `regression.spec.js::种子数据完整性与库存守恒` / `既有查询能力回归` |
| T7 | 前端功能与页面-接口联动：渲染、筛选、分页、新建、编辑、提交、审批、驳回、取消、校验错误、库存面板 | `functional.spec.js`（13 用例） |
| T8 | 性能：列表 3 轮×30 次中位数 <150ms、P95 <400ms；写链路 3 轮中位数 <1500ms；错误率 0 | `regression.spec.js::接口性能` |
| T9 | 交互性能：状态筛选往返 3 次取中位数 <1000ms | `regression.spec.js::交互性能` |
| T10 | 测试不绑定实现细节：参考解与另一套独立实现（Spring Web + 内存存储 / div 布局前端）均全通过；不完整实现与规避测试的变异体均失败 | `verifier/alt-implementation/`、`verifier/mutants/run_mutants.sh` |

## 9. 运行、配置与回滚

- 后端端口：环境变量 `SERVER_PORT`，默认 **18181**（`backend/src/main/resources/application.yml`）。
- 前端开发端口：15173（`vite.config.js`）；后端地址由 `VITE_API_BASE_URL` 配置，默认
  `http://127.0.0.1:18181`（`src/api/client.js`，可在运行时用 `globalThis.__API_BASE_URL__` 覆盖）。
- 低库存阈值：`app.low-stock-threshold` / 环境变量 `LOW_STOCK_THRESHOLD`，默认 10；
  修改后重启后端生效；回滚值 `10`。
- 数据库：H2 内存库，重启即重置为种子数据；无需外部数据库、账号或网络服务。
- 首次构建需要访问 Maven Central 与 npm registry；离线复跑可先在线执行
  `scripts/prepare-offline.sh` 填充 `offline-repo/`，之后 `OFFLINE=1 bash verifier/verify.sh`。

## 10. 来源与授权

- 全部业务代码、种子数据、测试与文档为本单原创（自建脱敏 fixture），随包以 MIT 许可交付，
  允许用于 AI 模型训练与评测及改写加工（详见仓库根 `LICENSES.md`）。
- 第三方依赖均为开源许可：Spring Boot（Apache-2.0）、Vue（MIT）、Vite（MIT）、
  Vitest（MIT）、@vue/test-utils（MIT）、jsdom（MIT）、H2（MPL-2.0 / EPL-1.0）。
- 不含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容。
