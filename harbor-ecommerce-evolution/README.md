# Harbor 任务：电商交易·跨模块功能演进（订单域 × 库存域 × 会籍账本域）

> 本题是一个可稳定复现的 Harbor 任务环境。任务说明、环境定义、参考解与判分测试均在
> `harbor-ecommerce-evolution/` 目录内；所有数据均为虚构，不需要外部账号或网络。

## 1. 场景概述

一个最小电商交易系统需要同时演进三个相互依赖的模块：

1. **订单域**：创建订单，记录商品、数量、单价、总价与状态；
2. **库存域**：扣减库存，必须使用行锁防止超卖，库存为 0 时后续请求失败；
3. **会籍账本域（ledger）**：每次订单写入追加一条不可变账本条目，按用户维护
   `membership_seq` 递增序列与 `prev_ledger_id` 前后向链路。

三个模块必须在**同一个数据库事务**内写入：任一步失败（用户不存在、库存不足、商品不存在）
必须整体回滚，不能出现订单已建但库存未扣、或库存已扣但账本缺失的半成品状态。

## 2. 目录结构

| 路径 | 角色 | 说明 |
|---|---|---|
| `README.md` | 任务说明 | 本文件（题面） |
| `migrations/001_init.sql` | 环境（已提供） | `users` / `products` / `inventory` / `orders`，含 Up / Down |
| `migrations/002_add_ledger.sql` | 环境（已提供） | `ledger_entries`、`users.membership_seq`、`orders.ledger_id` 与外键，含 Up / Down |
| `tools/migrate.py` | 环境（已提供） | 迁移运行器：`python -m tools.migrate up|down --dsn ...` |
| `tools/check_no_hardcoded_config.py` | 环境（已提供） | AST 扫描：证明配置未硬编码 |
| `seed.py` | 环境（已提供） | 确定性、可重复执行的虚构种子数据 |
| `tests/` | 判分测试 | 迁移、库存、账本、事务、配置、交付契约 |
| `solution/` | **待实现（参考解）** | 解题者需要实现的模块；空提交时该目录为空/缺失 |
| `mutation/`、`mutation-report.md` | 质量证据 | AST 变异测试 harness 与结果 |
| `milestones.md` | 交付证据 | 里程碑拆解、依赖图、检查点 |
| `trial-and-audit.md` | 交付证据 | 模型试做与反作弊审计记录 |
| `LICENSE.sources.md` | 交付证据 | 来源与授权说明 |
| `Dockerfile`、`docker-compose.yml` | 环境 | PostgreSQL 16 + 应用容器（端口见 §4） |

## 3. 数据库与环境

- 数据库：**PostgreSQL 16**（`docker compose` 内服务名 `db`，容器内端口 `5432`）。
- 宿主映射端口：**`55432`**（`127.0.0.1:55432 -> db:5432`）。
- 本地连接串（宿主/评审本机）：`postgresql://harbor:harbor@127.0.0.1:55432/harbor_test`
- 应用容器内连接串：`postgresql://harbor:harbor@db:5432/harbor_test`（`docker-compose.yml` 已通过 `ECOM_DATABASE_URL` 注入）
- Python：3.11+（镜像 `python:3.11-slim`；本地验证使用 3.12.3）
- 驱动：`psycopg2-binary==2.9.13`；测试：`pytest==9.2.0`（见 `requirements.txt`）

### 3.1 启动依赖

方式 A（Docker Compose，推荐）：

```bash
cd harbor-ecommerce-evolution
docker compose up --build -d
docker compose exec app pytest tests/ -v
```

方式 B（已有 PostgreSQL 16，不使用 Docker）：

```bash
cd harbor-ecommerce-evolution
createdb -h 127.0.0.1 -p 55432 -U harbor harbor_test   # 若尚未创建
pip install -r requirements.txt
ECOM_DATABASE_URL='postgresql://harbor:harbor@127.0.0.1:55432/harbor_test' \
  python -m pytest tests/ -v
```

> 判分测试为每个测试创建独立 PostgreSQL schema（`CREATE SCHEMA t_<uuid>`）并在结束时
> `DROP SCHEMA ... CASCADE`，不依赖旧库/旧表，也不污染 `public` schema。

## 4. 待实现的公共契约（`solution/`）

解题者必须在 `solution/` 下实现以下公开接口；判分测试只调用这些公开入口与数据库 SQL，
不依赖任何私有函数。

### 4.1 `solution/config.py`

- 数据类 `Config`，字段与默认值如下（全部可通过 `ECOM_*` 环境变量覆盖）；
- `Config.from_env()` 读取环境变量；
- `Config.p95(samples)`：对样本升序排序后返回**第 48 位**（1-based，即索引 47）；
  样本数少于 `p95_sample_size` 时抛 `ValueError`。

| 环境变量 | 默认值 | 回滚值 | 说明 |
|---|---:|---:|---|
| `ECOM_DATABASE_URL` | `postgresql://harbor:harbor@127.0.0.1:55432/harbor_test` | 同默认 | 应用连接串；Docker 内由 compose 覆盖为 `db:5432` |
| `ECOM_STATEMENT_TIMEOUT_MS` | `3000` | `3000` | 会话 `statement_timeout`（毫秒） |
| `ECOM_LOCK_TIMEOUT_MS` | `2000` | `2000` | 会话 `lock_timeout`（毫秒） |
| `ECOM_MAX_RETRIES` | `3` | `3` | 仅对序列化失败/死锁重试的最大次数 |
| `ECOM_RETRY_BACKOFF_SECONDS` | `0.02` | `0.02` | 线性退避基数：第 n 次重试 sleep `base * n` |
| `ECOM_P95_SAMPLE_SIZE` | `50` | `50` | P95 样本下限 |
| `ECOM_P95_RANK` | `48` | `48` | 升序 1-based 排名（48 位） |
| `ECOM_P95_MAX_MS` | `2000.0` | `2000.0` | 写接口 P95 上限（毫秒） |
| `ECOM_MAX_ERROR_RATE` | `0.05` | `0.05` | 并发异常请求比例上限 |
| `ECOM_MIN_CORRECTNESS` | `0.95` | `0.95` | 并发正确率下限 |

> 参数改动后重新启动测试/进程即生效（`Config.from_env()` 每次读取）；原地回滚把
> 环境变量恢复为上表「回滚值」即可。除 `solution/config.py` 外，`solution/` 其余文件
> **不得出现**整数 ≥2、浮点常量或连接串字面量（由 `tools/check_no_hardcoded_config.py`
> 用 AST 扫描验证）。

### 4.2 `solution/db.py`

- `connect(dsn=None, config=None)`：建立连接并设置 `statement_timeout` / `lock_timeout`；
- `run_transaction(dsn, fn, config=None)`：在单个事务中执行 `fn(conn)`；
  - 成功提交并返回结果；
  - 任何异常回滚后向上抛出；
  - 仅 `SerializationFailure` / `DeadlockDetected` 重试，最多 `max_retries` 次；
  - 结束时必须关闭连接。

### 4.3 `solution/inventory.py`

- `InsufficientStock(Exception)`：带 `product_id` / `requested` / `available` 属性；
- `reserve_stock(conn, product_id, quantity) -> int`：
  - `quantity <= 0` 抛 `ValueError`；
  - 使用 PostgreSQL 行级锁（悲观锁）先锁定该商品的库存行，再判断并扣减；
  - 行不存在抛 `LookupError`；
  - `on_hand < quantity` 抛 `InsufficientStock`；
  - 否则扣减并返回剩余库存；
- `reserve(dsn, product_id, quantity, config=None) -> int`：独立事务入口。

### 4.4 `solution/ledger.py`

- `LedgerChainError(Exception)`；
- `append_entry(conn, user_id, order_id, entry_type, amount_cents) -> dict`：
  - 使用行级悲观锁锁定 `users` 行；
  - 校验 `users.membership_seq` 与最新账本条目的 `membership_seq` 一致，不一致或用户
    为 `0` 但已有账本条目时抛 `LedgerChainError`；用户不存在抛 `LookupError`；
  - 追加 `membership_seq = current + 1`、`prev_ledger_id` 指向最新条目的账本行；
  - 更新 `users.membership_seq`；
  - 返回至少包含 `ledger_id` / `user_id` / `order_id` / `membership_seq` /
    `prev_ledger_id` / `entry_type` / `amount_cents` 的字典。

### 4.5 `solution/app.py`

- `create_order(dsn, user_id, product_id, quantity, *, order_id=None, config=None) -> dict`：
  - `quantity <= 0` 在任何数据库访问前抛 `ValueError`；
  - 读取商品单价（商品不存在抛 `LookupError`），总价按「单价 × 数量」计算；
  - 在**同一事务**内：扣减库存 → 插入订单 → 追加账本 → 回写 `orders.ledger_id`；
  - 任一步失败整体回滚；
  - 返回订单与账本字段（含 `order_id`、`unit_price_cents`、`total_cents`、
    `remaining_stock`、`ledger_id`、`membership_seq`、`prev_ledger_id` 等）。

## 5. 验收标准（评分口径）

1. **Harbor 环境完整且可复现**：任务说明、`Dockerfile`/`docker-compose.yml`、迁移与种子、
   参考解、判分测试齐全；空 schema 执行 `up` 后五张表齐全，执行 `down` 后全部消失。
2. **参考解通过判分，空提交不通过**：参考解下全部判分测试通过；删除 `solution/` 后
   全部判分测试失败。判分测试独立于参考解内部实现。
3. **变异测试**：对 `solution/` 注入算术、边界、条件反转三类变异算子，缺陷检出率 ≥ 80%，
   并附逐变异体明细（`mutation-report.md` + `mutation-results.json`）。
4. **里程碑与检查点**：`milestones.md` 含 Mermaid 依赖图、迁移/事务/追溯/并发四层里程碑
   及可执行检查点命令。
5. **模型试做与反作弊审计**：`trial-and-audit.md` 记录 prompt、输出、通过结果、起止时间戳、
   等待时长、token 用量；审计确认题面与测试不含参考解片段。
6. **来源与授权**：`LICENSE.sources.md` 逐项列素材、代码、数据来源与许可证，覆盖
   AI 模型训练与评测并允许改写加工。

## 6. 运行与验证

```bash
# 迁移（空 schema / 指定 DSN）
python -m tools.migrate up --dsn "$ECOM_DATABASE_URL"
python -m tools.migrate down --dsn "$ECOM_DATABASE_URL"
python seed.py --dsn "$ECOM_DATABASE_URL"

# 判分测试（Docker）
docker compose exec app pytest tests/ -v

# 判分测试（本地 PostgreSQL 16）
ECOM_DATABASE_URL='postgresql://harbor:harbor@127.0.0.1:55432/harbor_test' \
  python -m pytest tests/ -v

# 变异测试
python -m mutation.run_mutations

# 配置硬编码 AST 扫描
python -m tools.check_no_hardcoded_config

# 并发 / P95 指标测量与泄漏审计
python scripts/bench_metrics.py
python -m tools.audit_leakage
```
