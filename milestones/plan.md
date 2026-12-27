# 里程碑拆解与检查点（订单 17387）

对应投标方案 §4 的 4 个实施步骤；时间戳为 UTC，等待/耗时为实测或会话记录，
token 计数由运行环境未暴露（N/A），以落盘字符数作为可复核代理指标。

### M1 建模与迁移（对应方案第 1 步，预计 0.5 天）

- 时间戳：2026-12-27T13:45:00Z → 2026-12-27T13:50:00Z
- 等待/耗时：约 5 分钟（无外部等待）
- token 记录：runtime 未暴露 token 计数（N/A）；字符数代理 5,110 chars（`001_up.sql` + `001_down.sql` + `task.md`）
- 产物：`db/migrations/001_up.sql`、`db/migrations/001_down.sql`、`task.md`
- 检查点：
  - [x] `001_up.sql` 建 5 表（tenants / plans / users / usage_events / billing_runs），`usage_events` 含 `UNIQUE (tenant_id, event_id)`，金额列均为 `NUMERIC(20,4)`
  - [x] 空库执行 up：恰好 5 表且 `billing_runs` 0 行（`test_criterion_6_down_leaves_empty_db` 前置断言）
  - [x] 执行 down：按外键逆序删 5 表后 0 表（`test_criterion_6_down_leaves_empty_db`）
  - [x] `task.md` 写清租户维度、去重/精度/行锁口径与空库启动步骤

### M2 参考解与判分测试（对应方案第 2 步，预计 0.5 天）

- 时间戳：2026-12-27T13:50:00Z → 2026-12-27T13:58:00Z
- 等待/耗时：约 8 分钟（含首次 PostgreSQL 测试挂起排查；修正后 0.52s 跑完 6 用例）
- token 记录：runtime 未暴露 token 计数（N/A）；字符数代理 298,947 chars（含 244,150 bytes 生成种子；手写代码+测试 54,797 chars）
- 产物：`solution/{config,db,migrate_and_backfill,empty_submission}.py`、`mock_pg.py`、`grading/grader.py`、`fixtures/seed_usage.py`、`fixtures/usage_events.json`、`tests/test_pipeline.py`
- 检查点：
  - [x] `python3 -m solution.migrate_and_backfill` 在空库输出 `migrate: 5 tables created`、`backfill: 1200 rows inserted, 3 duplicates skipped, 0 errors`
  - [x] 重复回填输出 `0 rows inserted, 1203 duplicates skipped, 0 errors`，`usage_events` 保持 1200 行、`billing_runs` 保持 3 行
  - [x] 空提交仅 `SELECT 1`：`tables_after=[]`、`grade.passed=False`；参考解判分 `passed=true`（6/6 检查）
  - [x] 6 个判分用例在 mock 与 PostgreSQL 16.16 双后端各 `6 passed`（0.09s / 0.52s）
  - [x] `scripts/check_no_hardcode.py` AST 扫描 `passed=true`, `banned_literals=[]`, `env_access=[]`

### M3 变异测试与里程碑（对应方案第 3 步，预计 0.5 天）

- 时间戳：2026-12-27T13:58:00Z → 2026-12-27T14:09:00Z
- 等待/耗时：约 11 分钟（3 次 mutmut 全量运行：210→204 个变异体，末次 204/204 全杀）
- token 记录：runtime 未暴露 token 计数（N/A）；字符数代理 130,223 chars（`mutation_report.md/json` + 生成器 + `dependency_graph.md`）
- 产物：`tests/mutation_report.md`、`tests/mutation_results.json`、`scripts/mutation_report.py`、`scripts/run_mutation_tests.sh`、`milestones/dependency_graph.md`、`milestones/plan.md`
- 检查点：
  - [x] 首轮 mutmut 发现 24 个存活 ⇒ 补断言/重构后降到 1 个；定位 pytest 退出码 3 被 mutmut 2.5.1 误判 ⇒ 用 runner 归一化退出码
  - [x] 末轮 `total=204 killed=204 survived=0`（阈值存活 `<= 2` 通过）
  - [x] `tests/mutation_report.md` 含 `| 变异算子 | 被杀 | 存活 |` 汇总表与 204 行逐条明细
  - [x] `milestones/dependency_graph.md` 为 Mermaid 有向无环图（M1→M2、M2→M3、M1→M4、M3→M4）

### M4 模型试做、反作弊审计、来源与交付（对应方案第 4 步，预计 1 天）

- 时间戳：2026-12-27T14:09:00Z → 2026-12-27T14:15:00Z
- 等待/耗时：约 6 分钟（含最终全量回归与提交；无外部等待）
- token 记录：runtime 未暴露 token 计数（N/A）；字符数代理 35,593 chars（audit / SOURCES / docs / harbor / 证据脚本）
- 产物：`audit/model_trial.md`、`audit/anti_cheat.md`、`SOURCES.md`、`docs/orders/17387.md`、`harbor/*`、`docker-compose.yml`、`requirements-pipeline.txt`、`scripts/show_pipeline_flow.py`、`scripts/check_no_hardcode.py`
- 检查点：
  - [x] `audit/model_trial.md` 含模型名、提示词、5 条失败步骤与修正、时间戳/token/N/A 记录
  - [x] `audit/anti_cheat.md` 含 10 行「检查项 / 结果 / 风险 / 真人结论」，覆盖空提交、硬编码、数据虚构、双后端、变异测试、来源
  - [x] `SOURCES.md` 逐文件覆盖全部交付物并声明允许 AI 训练与改写加工
  - [x] 全量 `python3 -B -m pytest -q` 通过（55 passed）；改动已提交到 `order-17387`
