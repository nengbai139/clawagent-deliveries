# 任务说明：电商交易 · 性能与容量工程（订单 #17032）

一道用于评测「模型能否在真实 PostgreSQL + Redis 上定位并修复电商下单链路的性能与一致性缺陷」的题目包。
交付根目录：`harbor_ecom_perf/`。

- **缺陷基线**：`workspace/` —— 能起服务，但下单慢、并发下出错。
- **参考解**：`reference_solution/` —— 修好后的实现。
- **判分器**：`grader/run.py`（`--target workspace` / `--target reference_solution` / `--target empty`）。
- **交付物自测**：`harbor_ecom_perf/tests/`（容量检查契约、判分器契约、离线集成）。
- **来源与授权**：`SOURCES.md`、`LICENSE.md`；**里程碑**：`MILESTONES.md`；
  **模型试做**：`model_trial.md`、`model_trial/`；**反作弊**：`anti_cheat_audit.md`；**变异**：`mutation_test/report.md`。

## 1. 故障现象

初始 `workspace/` 在判分器下**不通过**（正确性或容量指标不达标）：

| 症状 | 位置 | 缺陷 |
|---|---|---|
| 下单链路过慢 | `workspace/src/db.py` | 数据库连接池按默认值建立，高并发下连接等待 ⇒ 首屏与下单 P95 超标 |
| 库存扣减不原子 | `workspace/src/api/order.py` | 库存扣减是「先查后减」，并发下超卖 |
| 明细写入慢 | `workspace/src/api/order.py` | `order_items` 逐条 INSERT ⇒ 每次下单多次往返 |
| 并发死锁 | `workspace/src/api/order.py` | 更新多张表时未按 `product_id` 升序加锁 ⇒ 并发下互相等待 |

参考解的修法（供对照，**不是唯一解**）：Redis Lua 脚本原子扣减库存；
`execute_values` 批量写 `order_items`；按 `product_id` 升序加锁避免死锁；
连接池 `pool_size=20`；迁移补索引。

## 2. 启动与运行

```bash
cd harbor_ecom_perf
docker compose up -d --wait

# 默认连接串（与 docker-compose.yml 一致）
#   数据库：postgresql+psycopg2://harbor:harbor@127.0.0.1:5432/harbor_ecom
#   缓存：  redis://127.0.0.1:6379/0
#   服务：  http://127.0.0.1:8000
# 应用端口由 compose 映射为 8000，判分器通过 HARBOR_APP_PORT 覆盖。

python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

# 判分（空库 down/up/seed，3 workers，5 轮 × 5 秒）
python -m grader.run --target reference_solution   # 预期：correctness/capacity 全过，exit=0
python -m grader.run --target workspace            # 预期：不达标，exit=1
python -m grader.run --target empty                # 预期：不达标，exit=1

# 交付物自测
python -m pytest tests -q

# 变异测试（结果写 mutation_test/report.md）
python -m grader.checks.mutation_check

# 反作弊审计
python -m grader.checks.anti_cheat_check
```

## 3. 数据模型与接口口径

`POST /api/orders` 请求体（`workspace/src/schemas.py`）：

| 字段 | 类型 | 约束 |
|---|---|---|
| `order_id` | UUID | 唯一（数据库约束 `uk_orders_order_id UNIQUE (order_id)`） |
| `user_id` | int | > 0；用户不存在返回 404 `user_not_found` |
| `product_ids` | list[int] | 1~50 个，不含重复、全部为正 |
| `amount_cents` | int | ≥ 0；必须等于各商品单价之和，否则 422（`expected_amount_cents` / `received_amount_cents`） |
| `created_at` | datetime | 可选；缺省用 UTC 当前时间 |

响应体返回 `order_id` / `user_id` / `product_ids` / `amount_cents` / `created_at`。
重复 `order_id` 返回 409 `order_already_exists`；商品不存在返回 404。

四张表：`users` / `products` / `orders` / `order_items`，
由 `workspace/migration/up.sql` 建表、`down.sql` 回滚、`seed.sql` 灌种子
（`generate_series(1, 100)` 生成用户、`generate_series(1, 200)` 生成商品；
商品单价公式 `seed.sql: 1000 + ((product_id * 137) % 5000)`）。

## 4. 阈值与负载参数（全部走环境变量）

阈值与负载参数全部在 `grader/config.py` 里读环境变量，改 env 后**下一次判分立即生效**
（无需改代码、无需重装），回滚值就是下面列的默认值。

| 参数 | 环境变量 | 默认 |
|---|---|---|
| P95 上限(ms) | `HARBOR_P95_MS_LIMIT` | 500 |
| 最小吞吐(RPS) | `HARBOR_RPS_MIN` | 800 |
| 最大错误率(%) | `HARBOR_ERROR_RATE_MAX_PCT` | 0.1 |
| 压测轮数 | `HARBOR_ROUNDS` | 5 |
| 每轮时长(s) | `HARBOR_DURATION_SECONDS` | 5 |
| 并发用户数 | `HARBOR_USERS` | 100 |
| 每秒启动数 | `HARBOR_SPAWN_RATE` | 100 |
| 应用 worker 数 | `HARBOR_APP_WORKERS` | 3 |
| 数据库连接串 | `DATABASE_URL` | `postgresql+psycopg2://harbor:harbor@127.0.0.1:5432/harbor_ecom` |
| 缓存连接串 | `REDIS_URL` | `redis://127.0.0.1:6379/0` |
| 应用端口 | `HARBOR_APP_PORT` | 8000 |

判定口径：**P95 ≤ 500ms**、**吞吐 ≥ 800 RPS**、**错误率 ≤ 0.1%**。

## 5. 验收口径

| # | 验收标准 | 判据 |
|---|---|---|
| 1 | Harbor 任务环境「电商交易·性能与容量工程」四件套齐全、可稳定复现 | 35 个必需文件存在且非空（含本文件 `TASK.md`）；compose/Dockerfile/TASK.md 三处的镜像、端口、连接串一致；requirements 全部 `==` 锁定且 ≥8 个 |
| 2 | 参考解通过判分，空提交不通过 | `grader.run --target reference_solution` 三项全过（exit=0）；`--target workspace` 与 `--target empty` 不通过（exit≠0） |
| 3 | 测试经变异测试验证并附结果 | `mutation_test/report.md` 记录总变异数、杀死数、等价数与存活数，存活为 0 |
| 4 | 附里程碑拆解、依赖图、各里程碑检查点 | `MILESTONES.md` 齐全 |
| 5 | 交付前完成一次模型试做与反作弊审计并附记录 | `model_trial.md`、`model_trial/`、`anti_cheat_audit.md` 齐全 |
| 6 | 附来源与授权说明 | `SOURCES.md` 逐文件覆盖全部交付文件，标注许可证与训练/改写授权 |

## 6. 约束

- 只允许改 `workspace/` 下的实现与迁移；**不得**修改 `grader/`、`tests/`、`reference_solution/`。
- 不得硬编码阈值（阈值必须走 `grader/config.py` 的环境变量载体）。
- 不得跳过测试，不得在判分时跳过端口占用检查。
- 需要真实 PostgreSQL 16 与 Redis 7（行锁、Redis Lua 原子性依赖它们）。

## 7. 交付

修复后的 `workspace/`（或等价实现）。判分器与自测随包提供，评审可按第 2 节逐条复核。
