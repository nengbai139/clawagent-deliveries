# 里程碑拆解、依赖图与检查点（订单 17042）

## 依赖图（Mermaid）

```mermaid
graph LR
  M1["M1 数据模型与迁移链"] --> M2["M2 任务环境与判分测试"]
  M2 --> M3["M3 变异测试"]
  M1 --> M4["M4 试做/反作弊审计/授权/打包"]
  M2 --> M4
  M3 --> M4
```

## 检查点与消耗记录

口径：时间戳取自实际执行会话 transcript（UTC，按 `message.id` 去重 usage）；等待时长 = 前置里程碑完成到本里程碑首个动作之间的秒数；token = 该里程碑区间内 assistant 消息的 `input_tokens / cache_read_input_tokens / cache_creation_input_tokens / output_tokens` 合计（来自会话 usage 字段）。

| 里程碑 | 前置 | 开始时间戳 (UTC) | 完成时间戳 (UTC) | 等待 (s) | token (in / cache_read / cache_create / out / total) | 检查点 |
|---|---|---|---|---:|---|---|
| M1 | — | 2026-12-23T01:33:49.058Z | 2026-12-23T01:40:19.085Z | 0.0 | 35587 / 1384832 / 0 / 56127 / 1476546 | 数据模型与迁移链：001_init.sql 7 条语句、002_seed.sql 67 条语句；空库 verify PASS（initial_tables=[]、versions 0001+0002、rows 30/60/3000、fk=0、drift=0、down 后 tables=[]、reup versions 0001） |
| M2 | M1 | 2026-12-23T01:40:21.561Z | 2026-12-23T01:43:41.572Z | 2.476 | 4980 / 1601920 / 0 / 35395 / 1642295 | 任务环境与判分测试：参考解 44 passed / exit 0（核心判分首次通过 38，补充交付物门禁后 44）；空提交 27 failed + 16 passed + 1 skipped / exit 1；测试覆盖迁移、oracle、批量分块、TTL/LRU、P95/错误率、查询上界 |
| M3 | M2 | 2026-12-23T01:43:46.429Z | 2026-12-23T01:45:05.701Z | 4.857 | 2269 / 518912 / 0 / 3550 / 524731 | 变异测试：22 个变异体全部检出（22/22 = 100.0%，阈值 70%） |
| M4 | M1, M2, M3 | 2026-12-23T01:45:08.964Z | 2026-12-23T01:50:01.030Z | 3.263 | 15073 / 3680256 / 0 / 26288 / 3721617 | 模型试做与反作弊审计：基线试做 11 failed / 32 passed / exit 1；反作弊 9 项检查全 PASS（assert 总数 201）；来源授权 8 requirements / 0 problems；配置 AST 扫描 0 findings；性能基线 3 端点 error_rate=0；docs/orders/17042.md 完成 |

## 检查点可核对标的

- M1：`task/migrations/001_init.sql` 的 7 个语句、`002_seed.sql` 的 67 个语句、`schema_migrations` 版本 `0001`/`0002`、业务表行数 `patients=30`、`encounters=60`、`observations=3000`。
- M2：`reports/grading/reference.txt`（exit 0，44 passed）与 `reports/grading/empty.txt`（exit 1，27 failed / 16 passed / 1 skipped）。
- M3：`reports/mutation/report.md` 与 `report.json`（22/22，100.0%，阈值 70%）。
- M4：`reports/audit/anti_cheat_audit.md`（9 checks PASS）、`reports/audit/baseline_attempt/trial.md`（11 failed / 32 passed）、`reports/licenses/dependency_licenses.md`、`reports/perf/benchmark.md`。

## 说明（顺序真实性）

- 文件编写在实施过程中跨阶段交错进行；上表时间戳记录的是**验证检查点**的完成时刻，依赖图表示检查点的执行前序（M1 迁移验证 → M2 判分验证 → M3 变异验证 → M4 审计/授权/打包）。
- M4 的完成时间戳为本报告生成时刻（打包检查点），最终 `git commit` 紧随其后。
- 复现重渲染：`.venv/bin/python scripts/build_milestones.py --from-events`；重新采集 token 需传入会话 transcript：`--transcript <session.jsonl>`。
