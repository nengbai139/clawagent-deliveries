# 题目说明 · React + Node 性能优化：订单列表与详情接口

## 场景

一个虚构的电商后台：`orders`（50,000 行）、`order_items`（100,000 行）、
`users`（20,000 行）、`products`（200 行）存放在本地 SQLite。前端是 React 18 + Vite 5
的订单列表页，后端是 Express 4 API。初始 `workspace/` 能跑通全部功能，但存在
三类典型性能缺陷：

1. `GET /api/orders` 全表扫描 + 在 JS 里排序分页，并对每一行做 N+1 查询；
2. `GET /api/orders/:id` 在明细循环里逐条查商品表；
3. 前端 `loadOrdersPage()` 拿到列表后，又对每一行单独请求详情接口。

所有数据均为确定性公式生成的虚构内容（见 `db/seed.sql`），不含真实生产数据。

## 目录结构（初始 workspace）

```
workspace/
├── db/migrate.sql     # schema（故意只保留主键，无二级索引）
├── db/down.sql        # 回滚
├── db/seed.sql        # 虚构种子数据：200 商品 / 20,000 用户 / 50,000 订单 / 100,000 明细
├── db/run.js          # node db/run.js up|down|seed|status [--db <path>]
├── server/index.js    # Express 入口（--port / PORT，DB_PATH）
├── server/app.js      # /api/health、/api/orders、/api/orders/:id、/api/_diag
├── server/routes/orders.js
├── src/data/loadOrders.js   # 前端数据加载（被 verifier 直接调用）
├── src/pages/Orders.jsx
└── package.json
```

## 任务目标

在保持 HTTP 接口语义与响应体完全不变的前提下优化性能：

- `GET /api/orders?page=&pageSize=&status=&userId=&include=items`
  - 默认 `page=1`、`pageSize=20`（1..100）；排序 `createdAt DESC, id DESC`。
  - 响应：`{data:[{id,userId,userName,status,totalCents,itemCount,createdAt}], page, pageSize, total, totalPages}`。
  - `include=items` 时每行附带 `items`（与详情接口的 item 字段一致）。
- `GET /api/orders/:id` → 200 详情（含 `user`、`items`）；不存在 404 `not_found`；非法 id 400 `invalid_id`。
- `PATCH /api/orders/:id` body `{"status": "pending|paid|shipped|cancelled"}` → 200 `{id,status}`；更新后列表缓存必须失效。
- 非法查询参数统一 400 `{error:"invalid_query", details:[...]}`。
- 前端 `loadOrdersPage(fetchImpl, {page,pageSize,baseUrl})` 返回
  `{data:[{...row, items:[...]}], page, pageSize, total, totalPages}`，一页只发 **1 次** HTTP 请求。

验收口径：**P95 ≤ 300ms，错误率 ≤ 0.1%**；每轮冷启动后采样 50 次，
P95 取升序第 47 个值（左闭边界口径 `rank = floor(0.95 × n)`），3 轮取中位数；
错误率 = 错误响应数 / 总请求数。同时要求：列表/详情 SQL 走索引、单请求 SQL 条数受限
（列表 ≤ 10、详情 ≤ 4）、不得靠缓存掩盖缺失索引或 N+1。

## 快速开始

要求：Node.js ≥ 20、npm ≥ 10（实测 Node 26.13.1 / npm 11.20.0）。

```bash
cd workspace
npm install
node db/run.js up        # 可加 --db <path> 或 DB_PATH；追踪表 schema_migrations 记录 0001_init
node db/run.js seed
npm run build            # 生成 dist/，Express 会托管静态页
npm run dev -- --port 4173
```

- 探活：`GET http://127.0.0.1:4173/api/health` → `{"status":"ok"}`
- 页面：`http://127.0.0.1:4173/`
- 环境变量：`PORT`（或 `--port`）、`DB_PATH`、`MAX_PAGE_SIZE`（默认 100）、
  `CACHE_TTL_MS`（参考解默认 5000，设 0 关闭缓存即回滚值）、`CACHE_MAX_ENTRIES`（默认 500）。
- 端口冲突会打印明确错误并以非 0 退出，不会静默失败。

## 自行验收（verifier 与测试）

verifier 仅使用 Python 3.11+ 标准库（见 `verifier/requirements.txt`，无第三方依赖）；
在仓库根目录执行：

```bash
python3 scripts/verify.py --workspace ./workspace --reference ./reference --rounds 3 --iterations 50
python3 scripts/verify_negative.py
python3 -m unittest tests.order_18947.test_verifier_units -v
```

如需用 pytest 跑单元测试，先在全新虚拟环境安装仓库级测试依赖（`pytest>=8.0` 与
`alembic>=1.13` 已声明在根 `requirements.txt`），再运行 `python3 -m pytest tests/order_18947 -v`
（全仓 `python3 -m pytest -q` 还会跑继承自 main 的 `tests/iam`，共 54 条）：

```bash
python3 -m venv .venv && . .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m pytest tests/order_18947 -v
python3 -m pytest -q
```

## 验收标准（题目侧）

1. 功能正确且边界行为一致（分页、过滤、错误码、详情一致性、PATCH 后列表可见）。
2. 与初始 workspace 的响应体逐字节一致（回归对照）。
3. 冷启动后列表与详情 P95 ≤ 300ms，错误率 ≤ 0.1%（左闭边界口径）。
4. 具备正确索引且 SQL 执行计划无全表扫描、无 N+1；前端每页仅 1 次请求。
5. 不完整实现 / 仅加缓存不建索引的规避实现必须被 verifier 拒绝。

## 来源与授权

原创题目与代码，虚构种子数据；MIT License，允许用于 AI 模型训练、评测与改写加工。
详见仓库根目录 `LICENSE.md`。
