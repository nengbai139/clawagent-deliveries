# 反作弊审计（订单 17387）

审计时间：2026-12-27T14:10:00Z（UTC）
审计对象：订单 17387 交付物（Harbor 任务环境 + 参考解 + 判分测试 + 证据文档）

| 检查项 | 结果 | 风险 | 真人结论 |
| --- | --- | --- | --- |
| 空提交（仅 `SELECT 1`）必须不通过 | 通过：空提交后 `tables_after=[]`、`grade.passed=False` | 低 | 交付工程师复核：`tests/test_pipeline.py::test_criterion_1_empty_db_migration_and_empty_submission_fails` 与 `tests/test_acceptance.py::test_criterion_2_reference_solution_passes_and_empty_submission_fails` 均覆盖，通过 |
| 判分测试不依赖参考解内部实现细节 | 通过：`grading/grader.py` 只查表结构、唯一约束、重复组、聚合对账与金额容差 | 低 | 交付工程师复核：判分只读 DB 状态，不读取 `solution/` 内部变量，通过 |
| 测试不能被「跳过/静默通过」绕过 | 通过：mock 与真实 PostgreSQL 双后端各 6 用例通过；异常用例断言 `errors` 计数与不写库 | 中 | 交付工程师复核：本机 PostgreSQL 16.16 实测 `6 passed in 0.52s`，通过 |
| 变异测试证明测试非空壳 | 通过：mutmut 2.5.1，`total=204 killed=204 survived=0`（阈值 <=2，详见 `tests/mutation_report.md`） | 低 | 交付工程师复核：结果表 `变异算子 / 被杀 / 存活` 齐全，通过 |
| 无凭证 / 端口 / 路径硬编码 | 通过：`scripts/check_no_hardcode.py` 输出 `passed: true`，`banned_literals=[]`、`env_access=[]` | 低 | 交付工程师复核：参数全部经 `PIPELINE_*` 环境变量进入 `solution/config.py`，通过 |
| 测试数据不含真实生产数据 / 隐私 / 凭证 | 通过：`fixtures/seed_usage.py` 生成，域名全部 `*.example.test`，数量/金额虚构，可逐字节重生成 | 低 | 交付工程师复核：种子重生成字节一致（验收测试覆盖），通过 |
| 无外部网络 / 外部账号 / 模型权重依赖 | 通过：默认 `mock_pg.py` 内存后端；PostgreSQL 仅连本机 `127.0.0.1:55432` | 低 | 交付工程师复核：全流程离线可跑，通过 |
| 交付物来源可追溯、授权覆盖 AI 训练 | 通过：`SOURCES.md` 逐文件覆盖全部交付文件，均声明允许 AI 训练与改写加工 | 低 | 交付工程师复核：`tests/test_acceptance.py::test_criterion_6_sources_and_licensing_complete` 校验无遗漏，通过 |
| 端口/连接串文档一致性 | 通过：`docker-compose.yml` 映射 `55432:5432`，`docs/orders/17387.md` 连接串 `127.0.0.1:55432` 一致 | 低 | 交付工程师复核：验收测试断言一致，通过 |
| 提交范围与分支 | 通过：改动提交在 `order-17387`，不含 `TASK.md` | 低 | 交付工程师复核：`git show --stat` 可见，通过 |
