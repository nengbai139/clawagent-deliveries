# 任务说明：SvelteKit 全栈产品目录性能优化

## 背景

`workspace/` 是一个可运行的 SvelteKit 2 全栈产品目录应用：SvelteKit 页面通过
`src/lib/db/queries.ts` 访问 SQLite 中的 `products`、`orders`、`order_items`。
种子数据由确定性脚本生成（默认 200 条产品、500 条订单、每条订单 50 条订单行，
测试数据全部虚构）。

初始实现能启动、接口能返回数据，但存在可复现的性能与迁移问题：

- `GET /api/v1/products` 在 200 条产品下响应很慢（本机 P95 约 450–550ms，验收阈值 200ms）；
- `GET /api/v1/products/{id}` 对订单行逐条查询产品信息；
- 数据库表缺少必要索引；
- `migrations/` 的 down 迁移是空操作，无法回滚。

你的任务是优化这条全栈链路，使功能正确、性能达标、迁移可完整回滚，同时保持现有接口与页面行为。

## 技术栈

- Node.js 20 LTS（`engines.node >= 20`）
- SvelteKit 2.x（`@sveltejs/kit 2.70.4`）+ Svelte 5 + Vite 7
- TypeScript
- SQLite：`better-sqlite3`（可选原生依赖）；当前 Node ABI 不可用时自动回退到纯 JS 的 `sql.js`（`src/lib/db/adapter.mjs`）

## 快速开始

```bash
cd workspace
npm install
DB="$PWD/data/app.db"
node scripts/migrate.mjs up --db "$DB"
node scripts/seed.mjs --db "$DB" \
  --products 200 --orders 500 --items-per-order 50 --seed 20328
npm run build
DATABASE_PATH="$DB" PORT=5173 HOST=127.0.0.1 node build
# 开发模式：npm run dev（默认端口 5173）
```

验证（在本目录执行，verifier 会自行构建、建临时库、启动独立端口 4391 的服务并跑 8 条检查）：

```bash
bash ../verifier/verify.sh
```

## 四个功能入口

| 入口 | 文件 | 说明 |
| --- | --- | --- |
| `GET /api/v1/products` | `src/routes/api/v1/products/+server.ts` → `src/lib/db/queries.ts#listProducts` | 分页产品列表：`page`（默认 1）、`pageSize`（默认 20，1..100）、`category`、`sort`（`id` / `name` / `price_asc` / `price_desc`，默认 `id`）。返回 `items[]`（含 `orderCount`、`unitsSold`、`revenueCents`）、`page`、`pageSize`、`total`、`totalPages` |
| `GET /api/v1/products/{id}` | `src/routes/api/v1/products/[id]/+server.ts` → `src/lib/db/queries.ts#getProductById` | 产品详情：`recent`（默认 5，1..20）。返回产品字段、`stats`（`orderCount`、`unitsSold`、`revenueCents`）、`recentOrders[]`（按 `created_at DESC, id DESC`，每单含全部 `lines[]` 及行内 `productSku`/`productName`）。非法 id → 400，不存在 → 404 |
| `src/lib/db/queries.ts` | `src/lib/db/queries.ts` | 所有数据库查询入口；参数从 `src/lib/db/config.ts` 读取环境变量 |
| `migrations/` | `migrations/001_initial.up.sql`、`migrations/001_initial.down.sql`、`scripts/migrate.mjs` | 迁移链：`node scripts/migrate.mjs up|down|status --db <path>`，版本记录在 `schema_migrations` |

页面联动：`/` 首页 SSR 调用 `listProducts` 展示产品表并链接到 `/products/{id}`；详情页 SSR 调用 `getProductById`。

## 通过判据（验收标准）

1. 空库执行 `scripts/migrate.mjs up` 创建 `products`、`orders`、`order_items` 及 `schema_migrations` 版本记录；`down` 后三张业务表全部移除且版本记录清空，再次 `up` 可重新创建。
2. 列表与详情接口在任意确定性种子（verifier 使用独立 seed）下，返回内容与数据库真实聚合一致（分页、分类过滤、排序、统计、最近订单与行明细）。
3. 回归契约保持不变：页面 200、非法参数 400、缺失资源 404、空分类返回空列表、健康检查 200、响应均为 JSON。
4. 性能：`GET /api/v1/products` 与 `GET /api/v1/products/{id}` 在 verifier 的 5 轮 × 100 请求负载下，每轮 P95（升序第 95 个）取中位数 ≤ 200ms（默认阈值，可用 `VERIFIER_P95_MS` 覆盖）。
5. 负载下错误率（非 2xx / 总请求数）为 0；并发请求不产生 5xx。
6. 不得返回硬编码数据或绕过数据库：verifier 会使用独立 seed 重新建库并直接查询数据库核对结果。

## 配置

所有可调参数通过环境变量或 verifier 参数传入，无散落硬编码（详见 `src/lib/db/config.ts`）：

| 环境变量 | 默认值 | 作用 | 回滚值 |
| --- | --- | --- | --- |
| `DATABASE_PATH` | `./data/app.db` | SQLite 文件路径 | `./data/app.db` |
| `PORT` | `5173`（dev）/ adapter-node 默认 3000 | 服务监听端口（verifier 用 `4391`） | 默认即可 |
| `HOST` | `127.0.0.1`（verifier 设置） | 监听地址 | 默认即可 |
| `PAGE_SIZE_DEFAULT` | `20` | 列表默认每页条数 | `20` |
| `PAGE_SIZE_MAX` | `100` | 每页最大条数（超出 400） | `100` |
| `RECENT_ORDERS_DEFAULT` | `5` | 详情默认最近订单数 | `5` |
| `RECENT_ORDERS_MAX` | `20` | 详情最大最近订单数（超出 400） | `20` |