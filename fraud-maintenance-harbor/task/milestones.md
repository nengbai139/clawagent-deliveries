# 里程碑拆解、检查点与检查命令

每个里程碑都列出：前置依赖、预计耗时、产出文件、检查点和可执行检查命令。
所有命令均假设当前目录为 `fraud-maintenance-harbor/`。

## M1 · 环境与基线迁移

- 前置依赖: 无
- 预计耗时: 0.5 天（4 小时）
- 产出: `env/schema.sql`, `env/migrations/001_init.up.sql`, `env/migrations/001_init.down.sql`, `env/migrate.py`, `env/seed.py`
- 检查点:
  - [x] 空库执行 `env/migrate.py up --to 1` 建出 users / rules / transactions 三表与索引
  - [x] `001_init.down.sql` 可完整回滚，无残留业务表
  - [x] 固定 `--seed 202608122` 两次生成 40 用户 / 8 规则 / 400 交易完全一致
  - [x] `PRAGMA integrity_check` 为 ok，`PRAGMA foreign_key_check` 为空
- 检查命令:
  ```bash
  python env/migrate.py --db /tmp/m1-17135.db up --to 1
  python -m pytest tests/test_env.py -k "migrations or seed" -q
  ```

## M2 · 基线规则引擎与阈值演进（第 1 轮）

- 前置依赖: M1
- 预计耗时: 1 天（8 小时）
- 产出: `solution/scoring_engine.py`, `tests/test_scoring.py`
- 检查点:
  - [x] `apply_rule` 从 rules 表读取阈值/权重，闭区间含端点、渠道过滤、停用规则忽略
  - [x] 修改 rules 表阈值后无需改代码即生效
  - [x] `decision_for_score` 在 59/60 分边界正确切分 approve/reject
  - [x] 非法金额/分数抛 `ValueError`
- 检查命令:
  ```bash
  python -m pytest tests/test_scoring.py -k "threshold or empty" -q
  ```

## M3 · 关联特征聚合（第 2 轮）

- 前置依赖: M1, M2
- 预计耗时: 1 天（8 小时）
- 产出: `solution/scoring_engine.py`, `task/brief.md`
- 检查点:
  - [x] 24h 窗口闭区间过滤，且按 `txn_id` 排除当前交易
  - [x] 笔数/设备/商户/金额四类特征按阈值加分，总分封顶 100
  - [x] 空用户特征全 0；其他用户历史不串扰；NULL/空设备不计入去重
  - [x] 空用户端到端获批并写入审计
- 检查命令:
  ```bash
  python -m pytest tests/test_scoring.py -k aggregate -q
  ```

## M4 · 并发扣减上限（第 3 轮）

- 前置依赖: M1, M2
- 预计耗时: 0.75 天（6 小时）
- 产出: `solution/scoring_engine.py`
- 检查点:
  - [x] `check_concurrency_limit` 在 `BEGIN IMMEDIATE` 内原子计数并写入 pending 交易
  - [x] 8 线程同 user 上限 3 时恰好准入 3 笔；另一用户上限独立生效
  - [x] `max_concurrent=0` 一律拒绝；事务中连接抛 `ValueError`
  - [x] 重复 `txn_id` 抛 `DuplicateTransactionError`，不重复计数/审计
- 检查命令:
  ```bash
  python -m pytest tests/test_scoring.py -k concurrent -q
  ```

## M5 · 审计追溯、判分与交付审计（第 4 轮）

- 前置依赖: M1, M3, M4
- 预计耗时: 1 天（8 小时）
- 产出: `env/migrations/002_add_audit.up.sql`, `env/migrations/002_add_audit.down.sql`, `tests/grader.py`, `tests/mutation_report.md`, `audit/model_trial.md`, `audit/anti_cheat_audit.md`, `LICENSE.sources.md`
- 检查点:
  - [x] 002 迁移新增 `transactions.audit_version` 与 `audit_logs` 表，与最终 `schema.sql` 结构一致
  - [x] `write_audit` 校验字段并回填 `transactions.audit_version`
  - [x] `grader.py` 参考解 60 分、空提交 0 分、硬编码/篡改测试 0 分
  - [x] 变异测试报告变异体数 >= 20 且杀灭率 >= 85%
  - [x] 模型试做记录含提示词、输出、判分得分、时间戳/等待时长/token；反作弊审计覆盖三种作弊方式且均为 0 分
- 检查命令:
  ```bash
  python tests/grader.py
  python -m pytest tests/ -q
  ```
