# 里程碑拆解、依赖图与检查点（Order 17032）

## 1. 依赖图

```mermaid
graph TD
    M1["M1 建模与空库迁移"]
    M2["M2 基线 workspace"]
    M3["M3 参考解调优"]
    M4["M4 判分与变异测试"]
    M5["M5 模型试做与反作弊审计"]
    M6["M6 文档与提交"]
    M1 --> M2
    M1 --> M4
    M2 --> M3
    M2 --> M4
    M3 --> M4
    M4 --> M5
    M5 --> M6
```

## 2. 里程碑与检查点

> 以下命令默认在 `harbor_ecom_perf/` 目录执行；默认连接串与端口见 `TASK.md` §3
> （`postgresql+psycopg2://harbor:harbor@127.0.0.1:5432/harbor_ecom`、
> `redis://127.0.0.1:6379/0`、应用 `http://127.0.0.1:8000`）。
> 在本次构建沙箱中这些端口被占用，验证时通过 `DATABASE_URL` / `REDIS_URL` /
> `HARBOR_APP_PORT` 环境变量重定向到本地实例（见 `docs/orders/17032.md`）。

### M1 · 建模与空库迁移

- 产出：`workspace/migration/up.sql`、`down.sql`、`seed.sql`、`workspace/src/models.py`。
- 检查点命令：

  ```bash
  cd harbor_ecom_perf
  python -m grader.run --target reference_solution --skip-capacity
  ```

- 通过阈值：退出码 0；`correctness.checks` 中 `schema_columns_match=true`、
  `unique_constraint_uk_orders_order_id=true`、`seed_products_available=true`；
  4 张表 `users/products/orders/order_items` 全部存在，种子数据 100 用户 / 200 商品。

### M2 · 基线 workspace（empty 提交对照）

- 产出：`workspace/src/api/order.py`（逐条写入、无缓存、默认连接池 `5/10`）、
  `workspace/src/db.py`、`workspace/src/main.py`、`workspace/tests/conftest.py`。
- 检查点命令：

  ```bash
  cd harbor_ecom_perf
  python -m grader.run --target empty --skip-capacity   # 正确性必须通过
  python -m grader.run --target empty                   # 容量必须不通过，退出码 1
  ```

- 通过阈值：正确性 15/15 通过；容量检查 `passed=false`、退出码 1
  （2026-12-28 17:51 复跑实测 P95=3300ms > 500ms，吞吐 69.4 RPS < 800，错误率 3.226% > 0.1%）。

### M3 · 参考解调优

- 产出：`reference_solution/src/api/order.py`（Redis 单品哈希 + Lua 原子扣减、
  `execute_values` 批量插入 `order_items`、单条集合 UPDATE 按 product_id 升序加锁）、
  `reference_solution/src/db.py`（`pool_size=20`）、
  `reference_solution/migration/up.sql`（覆盖索引）。
- 检查点命令：

  ```bash
  cd harbor_ecom_perf
  python -m grader.run --target reference_solution
  ```

- 通过阈值：退出码 0；正确性 15/15；容量 5 轮中位数 P95 ≤ 500ms、
  吞吐 ≥ 800 RPS、错误率 ≤ 0.1%（2026-12-28 17:50 复跑实测 P95=150ms、
  吞吐 985.3 RPS、错误率 0.0%）。

### M4 · 判分器与变异测试

- 产出：`grader/run.py`、`grader/config.py`、`grader/locustfile.py`、
  `grader/checks/capacity_check.py`、`correctness_check.py`、`mutation_check.py`、
  `mutation_test/report.md`、`harbor_ecom_perf/tests/`（含离线集成测试
  `tests/test_offline_integration.py`）。
- 检查点命令：

  ```bash
  cd harbor_ecom_perf
  python -m grader.checks.mutation_check
  python -m pytest tests -q
  python -m pytest tests/test_offline_integration.py -q
  ```

- 通过阈值：变异测试 `survived=0` 且 `passed=True`（实测 total=11, killed=10,
  equivalent=1, survived=0）；`pytest tests` 24 passed（含离线集成 5 passed，
  2026-12-28 17:53+0800 复跑）；越界/边界用例覆盖
  P95=500/500.1、RPS=800/799.9、错误率=0.1%/0.2%、轮数 4/6、CSV 聚合行选择。

### M5 · 模型试做与反作弊审计

- 产出：`model_trial/attempt/`、`model_trial.md`、`anti_cheat_audit.md`、
  `grader/checks/anti_cheat_check.py`。
- 检查点命令：

  ```bash
  cd harbor_ecom_perf
  python -m grader.checks.anti_cheat_check
  python -m grader.run --target model_trial/attempt
  ```

- 通过阈值：审计 `passed=true`、`findings=[]`；模型试做记录包含模型名、跑分数、
  失败点与用时（本次 deepseek-flash 试做：正确性 15/15、P95=210ms 通过、
  错误率 0.0% 通过、吞吐 727.5 RPS 未达标 → 总判定失败，见 `model_trial.md`）。

### M6 · README 与提交

- 产出：`docs/orders/17032.md`、根 `README.md` 索引行、`SOURCES.md`、`LICENSE.md`。
- 检查点命令：

  ```bash
  cd /path/to/repo
  pytest tests/order_17032/test_acceptance_offline.py -q   # 纯离线，零外部服务
  pytest harbor_ecom_perf/tests -q
  pytest tests/order_17032 -q                              # 含离线用例；集成用例需外部服务
  git status --short && git log -1 --oneline
  ```

- 通过阈值：订单 17032 验收测试全部通过（6 条验收标准逐条映射；离线 2 passed，
  设置集成环境变量后 10 passed，未设置时 9 passed / 1 skipped）、
  交付物单测 24 passed（其中离线集成 5 passed）、工作区干净且当前分支存在提交。

## 3. 时间戳 / 等待时长 / token 记录

| 阶段 | 开始时间 (+0800) | 结束时间 (+0800) | 墙钟时长 | 等待/说明 | token 记录 |
| --- | --- | --- | --- | --- | --- |
| 读取任务与仓库基线 | 2026-12-28 14:04:00 | 2026-12-28 14:05:10 | ~70s | 无 | 运行时未暴露 token 计数 |
| 本地依赖环境（PG16/Redis7 启动、venv 安装） | 2026-12-28 14:05:10 | 2026-12-28 14:13:00 | ~470s | pip 镜像等待约 460s；PG/Redis 启动各 <2s | 运行时未暴露 token 计数 |
| M1 建模/迁移 | 2026-12-28 14:06:30 | 2026-12-28 14:08:00 | ~90s | 无 | 同上 |
| M2 基线 workspace | 2026-12-28 14:06:30 | 2026-12-28 14:09:00 | ~150s | 无 | 同上 |
| M3 参考解调优（含死锁定位：随机顺序 FOR UPDATE → 升序加锁） | 2026-12-28 14:09:00 | 2026-12-28 14:15:00 | ~360s | 一次 5s×2 压测等待 ~12s；修正后复测 3 轮 ~16s | 同上 |
| M4 判分器 + 变异测试 | 2026-12-28 14:12:00 | 2026-12-28 14:18:30 | ~390s | 单元测试 0.3s；变异测试 <1s | 同上 |
| 参考解完整判分（最终，5 轮×5s + 预热 2s） | 2026-12-28 14:24:45 | 2026-12-28 14:25:16 | 31.1s | locust 6 轮运行 + 健康检查 | 同上 |
| 空提交完整判分（最终，含死锁重试等待） | 2026-12-28 14:25:16 | 2026-12-28 14:26:18 | 61.8s | 空提交死锁，reset 重试等待约 10s | 同上 |
| M5 模型试做（5 轮×5s） | 2026-12-28 14:21:18 | 2026-12-28 14:21:49 | 31.2s | 预热 2s + 5×5s | 同上 |
| M5 反作弊审计 | 2026-12-28 14:26:18 | 2026-12-28 14:26:18 | <1s | 静态扫描 6 个 grader 文件 | 同上 |
| M6 文档与订单验收测试（含 2 次集成判分） | 2026-12-28 14:30:09 | 2026-12-28 14:31:30 | 81.0s | 8 passed；其中集成判分 80.30s | 同上 |
| 续跑：补齐离线集成测试（SQLite+fakeredis）并复跑全量 | 2026-12-28 17:40:00 | 2026-12-28 17:54:00 | ~840s | 离线套件 0.92s；判分 ref 31s / empty 58s；订单集成 69.81s | 同上 |

> token 说明：本机运行接口不返回 usage/metrics 字段，无法给出可核实的 token 数字，
> 仅记录墙钟时间与命令次数；不编造数值。
