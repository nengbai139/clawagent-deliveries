# Harbor 任务：电商交易 · 多轮需求演进的持续维护（困难）

本任务模拟一个真实电商交易后端的持续维护：初始仓库只有一张 `orders` 骨架表，
需求分 **3 轮**逐步演进。每一轮都必须在不破坏上一轮行为的前提下补齐数据库迁移、
业务接口与测试。任务环境可离线稳定复现，所有数据均为虚构。

## 1. 初始环境

仓库根目录（下称 `$TASK_ROOT`）包含：

| 路径 | 说明 |
|---|---|
| `env/init.sql` | 初始 schema：仅 `orders(order_id TEXT PRIMARY KEY)` 骨架 |
| `env/docker-compose.yml` | 启动 PostgreSQL 16（宿主端口 **`55432`** → 容器 `5432`）并自动执行 `env/init.sql` |
| `env/seed.py` | 按轮次生成虚构种子数据：`--round 1|2|3 --db <DSN 或 sqlite 文件>` |
| `grader/` | 判分器与判例（`grade.py`、`checks/`、`local_fallback.py`、`mutants/`） |
| `workspace/` | **你的提交目录**（初始为空：无迁移、无业务代码） |

### 启动依赖（二选一）

```bash
cd ecommerce-evolution-harbor
docker compose up -d          # PostgreSQL 16，端口 55432（健康检查通过约 3-5 秒）
# DSN：postgresql://harbor:harbor_local_dev_pw@localhost:55432/ecommerce
```

若本机 Docker 不可用（兜底，同构语义）：

```bash
python grader/grade.py --submission workspace --backend sqlite
```

生成虚构种子数据（迁移完成后执行，可重复执行幂等）：

```bash
python env/seed.py --round 1 --db local_ecommerce.db
python env/seed.py --round 3 --db postgresql://harbor:harbor_local_dev_pw@localhost:55432/ecommerce
```

判分器在 SQLite 上用 `BEGIN IMMEDIATE` 串行化写事务，在 PostgreSQL 上用
`SELECT ... FOR UPDATE` 行锁；两种后端行为契约一致。端口 `55432` 与上述 DSN 一致，
改端口须同时改 `env/docker-compose.yml` 与本文件。

## 2. 提交契约（你需要在 `workspace/` 下交付）

### 2.1 迁移

- `workspace/migrations/001_*.up.sql` / `001_*.down.sql`
- `workspace/migrations/002_*.up.sql` / `002_*.down.sql`
- `workspace/migrations/003_*.up.sql` / `003_*.down.sql`

SQL 必须同时兼容 SQLite 3.35+ 与 PostgreSQL 14+（判分器会按文件名升序执行 `*.up.sql`，
按降序执行 `*.down.sql`）。`down` 必须能把 schema 还原成 `env/init.sql` 的骨架状态。

### 2.2 Python 接口（`workspace/api/` 包）

判分器通过 `sys.path.insert(0, workspace)` 后 `import api`，并调用以下公开函数。
参数 `db` 是 `api.db.connect(dsn)` 返回的对象；`api.db.connect` 接受
`sqlite:///path`、`sqlite:///:memory:` 或 `postgresql://...`。

| 函数 | 语义 |
|---|---|
| `api.db.connect(dsn) -> db` | 建立连接；`db.transaction()` 上下文管理器提供写事务 |
| `api.create_order(db, order_id, sku_id, qty, unit_price_cents, created_at=None) -> dict` | 新建订单，状态 `pending`；返回含 `total_price_cents = qty * unit_price_cents` |
| `api.transition_order(db, order_id, to_status, actor="system", occurred_at=None) -> dict` | 状态机流转，写审计事件；`paid` 时原子预占库存，`paid -> cancelled` 时释放库存 |
| `api.get_order(db, order_id) -> dict \| None` | 查询订单 |
| `api.list_order_events(db, order_id) -> list[dict]` | 按 `event_seq` 升序返回审计事件 |
| `api.seed_inventory(db, sku_id, available_qty, updated_at=None) -> dict` | 幂等初始化 SKU 库存 |
| `api.get_inventory(db, sku_id) -> dict \| None` | 查询 `available_qty` / `reserved_qty` |
| `api.reserve_inventory(db, order_id, sku_id, qty, occurred_at=None) -> dict` | 低层预占（行锁 + 唯一约束） |
| `api.release_inventory(db, order_id, sku_id, occurred_at=None) -> dict` | 释放该订单预占并恢复可用库存 |
| `api.get_reservation(db, order_id, sku_id) -> dict \| None` | 查询预占记录 |

错误类型（`workspace/api/errors.py`，判分器按类名/继承判断，不按文案）：
`ValidationError`、`OrderNotFoundError`、`InvalidTransitionError`、
`InsufficientStockError`、`ReservationConflictError`，均继承自 `ApiError`。

所有时间字段为 UTC ISO-8601 字符串，形如 `2026-01-01T00:00:00Z`。
金额一律用整数分（cents），禁止浮点。

## 3. 三轮需求（逐轮叠加，前一轮行为不得回退）

### Round 1 — 基础订单表与状态机

1. 迁移 `001`：在 `orders` 骨架上建完整订单表，字段
   `order_id TEXT PRIMARY KEY`、`sku_id TEXT NOT NULL`、`qty INTEGER NOT NULL CHECK (qty > 0)`、
   `unit_price_cents INTEGER NOT NULL CHECK (unit_price_cents >= 0)`、
   `status TEXT NOT NULL CHECK (status IN ('pending','paid','shipped','cancelled'))`、
   `created_at TEXT NOT NULL`。
2. 订单创建校验：空 ID / 非正整数 `qty` / 负金额 / `bool` 假整数一律 `ValidationError`。
3. 合法状态迁移：`pending -> paid|cancelled`、`paid -> shipped|cancelled`；
   `shipped` / `cancelled` 为终态。非法迁移抛 `InvalidTransitionError`，不改库。
4. 未知订单抛 `OrderNotFoundError`；重复 `order_id` 被主键拒绝。

### Round 2 — 订单事件审计

1. 迁移 `002`：`order_events(order_id, event_seq, from_status, to_status, actor, occurred_at)`，
   主键 `(order_id, event_seq)`，`event_seq >= 1`，`to_status` 受 CHECK 约束，
   `order_id` 外键引用 `orders(order_id) ON DELETE CASCADE`，索引 `(order_id, occurred_at)`。
2. `create_order` 在同一事务内写第一条事件 `event_seq=1, from_status=NULL, to_status='pending'`。
3. 每次**成功**的 `transition_order` 在同一事务内追加下一条 `event_seq`（订单行锁内取
   `MAX(event_seq)+1`），记录 `from_status`/`to_status`/`actor`/`occurred_at`。
4. 失败的迁移（非法状态、库存不足）必须整体回滚：订单状态、库存、事件数均不变。

### Round 3 — 库存行锁与唯一约束并发控制

1. 迁移 `003`：
   - `sku_inventory(sku_id TEXT PRIMARY KEY, available_qty INTEGER NOT NULL CHECK (available_qty >= 0), reserved_qty INTEGER NOT NULL DEFAULT 0 CHECK (reserved_qty >= 0), updated_at TEXT NOT NULL)`
   - `inventory_reservations(reservation_id TEXT PRIMARY KEY, order_id TEXT NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE, sku_id TEXT NOT NULL REFERENCES sku_inventory(sku_id), qty INTEGER NOT NULL CHECK (qty > 0), status TEXT NOT NULL CHECK (status IN ('reserved','released')), reserved_at TEXT NOT NULL, released_at TEXT, UNIQUE (order_id, sku_id))`
   - 索引 `(sku_id, status)`。
2. `transition_order(... -> paid)` 在同一事务内预占库存：PostgreSQL 使用
   `SELECT ... FROM sku_inventory WHERE sku_id = ? FOR UPDATE` 行锁，再校验
   `available_qty >= qty` 并更新；SQLite 使用 `BEGIN IMMEDIATE` 写事务取得同等串行化效果。
   库存不足抛 `InsufficientStockError`，订单维持原状态、不写事件、不扣库存。
3. 同一 `(order_id, sku_id)` 不允许重复预占：已存在预占记录抛
   `ReservationConflictError`，库存不变；`UNIQUE (order_id, sku_id)` 作为数据库层兜底。
4. 并发场景：N 个订单同时对同一 SKU 支付，成功数 × qty ≤ 初始库存，且
   `available_qty + reserved_qty == 初始库存` 恒成立，不允许超卖或负库存。
5. `paid -> cancelled`：释放预占（`status='released'`、写 `released_at`），恢复
   `available_qty` 并扣减 `reserved_qty`。`pending -> cancelled` 不触碰库存。

## 4. 判分命令与完成判据

```bash
cd ecommerce-evolution-harbor
python grader/grade.py --reference --backend sqlite   # 参考解：退出码 0，全部检查 PASS
python grader/grade.py --empty --backend sqlite       # 空提交：退出码 1，存在 FAIL
python grader/grade.py --submission workspace --backend sqlite   # 你的提交：退出码 0 即完成
python grader/grade.py --reference --round 1 --backend sqlite    # 里程碑 1 检查点子集
```

PostgreSQL 后端（Docker 已启动，端口 55432）：

```bash
python grader/grade.py --reference --backend postgres \
  --dsn postgresql://harbor:harbor_local_dev_pw@localhost:55432/ecommerce
```

完成判据：`--submission workspace` 退出码 0，所有判例 PASS，判分输出中
`failed == 0`；空提交 `--empty` 非 0；`down` 迁移后可回到骨架 schema。
判分器不会比对文件哈希或要求特定实现写法，只看迁移后的 schema 与接口行为。

## 5. 数据与合规

- 所有订单、SKU、库存数据均为 `env/seed.py` 用固定随机种子生成的虚构数据
  （`FICT-` 前缀），不含真实个人信息、有效凭证或生产数据。
- 允许用于 AI 模型训练与评测并允许改写；详见 `SOURCES.md` 与 `LICENSE.md`。
