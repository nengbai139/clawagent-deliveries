# 模型试做记录（Model Trial Report）

- 模型执行器：Claude Code 通用子代理（`general-purpose`，独立上下文，仅提供 `TASK.md` 与 `env/` 故障基线）
- 输入提示 / Input prompt：隔离试做工作区 `<trial_root_1>/TASK.md` 与 `<trial_root_2>/TASK.md`（要求只在隔离目录内实现 `env/app/*` 与 `env/migrations/0001_init.{up,down}.sql`，禁止读取仓库/判分/参考解，禁止公网检索；本地 PostgreSQL 16 端口 55433 供自测）
- 判分命令 / Grading command：

```bash
FINOBS_HARBOR_ROOT=<trial_root> \
FINOBS_DATABASE_URL='postgresql://finobs:finobs@127.0.0.1:55433/finobs' \
PYTHONPATH=<trial_root>/reference \
python -m pytest tests --ignore=tests/test_deliverables.py -q -p no:cacheprovider
```

（与 `verifier/checks/solution_check.py` 使用同一套 `reference/tests/` 实现用例 45 个；`test_deliverables.py` 的 5 个用例检查本交付仓库自带的里程碑/来源/试做文档，不属于试做工作区内容。）

## 试做 #1（初始 `TASK.md` 版本）

- **开始时间戳 / Start timestamp**：`2026-12-28T07:37:25Z`
- **结束时间戳 / End timestamp**：`2026-12-28T07:41:04Z`
- **等待时长 / Wall-clock duration**：`219 s`（子代理上报 `201094 ms`）
- **Token 记录 / Token usage**：`64827` tokens（子代理上报 `subagent_tokens=64827`，`tool_uses=29`）
- **输入提示摘要 / Prompt summary**：`TASK.md` SHA256 `be4053e09ac62507aa2ae2f901d48b0eb14befc1c5b2b4d1645eaf5f1ec0c02f`，隔离工作区 `env/` 基线 + 本地 PostgreSQL 16（55433）自测。
- **输出摘要 / Output summary**：创建 `env/app/observe.py`、重写 `env/app/ledger_svc.py`、更新 `env/app/main.py`，新增 `env/migrations/0001_init.{up,down}.sql`；自测覆盖迁移 up/down、种子对账（4 接受 / 5 拒绝、error_rate=5/9）、JSON 日志与指标。
- **判分结果 / Grading result**：**FAIL**，`42 passed, 3 failed`（`1.50s`）。失败用例与原因：
  1. `test_configure_logging_is_idempotent_and_writes_json`：试做实现未给 handler 打 `_finobs_handler` 标记（测试过度绑定内部标记，已在后续测试中改为断言 `len(logger.handlers) == 1`）；
  2. `test_reconcile_emits_structured_logs_for_each_outcome`：`reconciliation.completed` 日志把 `accepted_batches`/`rejected_batches` 写成整数计数而非结果里的列表（`TASK.md` 已补充“与返回结果相同的列表”）；
  3. `test_reconcile_duration_rounding_and_result_keys_exact`：`p95_ms` 被四舍五入到 3 位小数（测试容差已放宽至 0.001 并明确日志/指标口径）。
- **试做暴露的问题与修订**：据此修订 `TASK.md`（明确 completed 事件字段为列表）与两个判分用例的过严断言，再用修订后的 `TASK.md` 重新试做。

## 试做 #2（修订后 `TASK.md`，最终验收试做）

- **开始时间戳 / Start timestamp**：`2026-12-28T07:41:36Z`
- **结束时间戳 / End timestamp**：`2026-12-28T07:45:34Z`
- **等待时长 / Wall-clock duration**：`238 s`（子代理上报 `221339 ms`）
- **Token 记录 / Token usage**：`70505` tokens（子代理上报 `subagent_tokens=70505`，`tool_uses=35`）
- **输入提示摘要 / Prompt summary**：`TASK.md` SHA256 `3a92264648a3fe80bc5a452a20bf0af7de493d36195234040d4adb7ae1ecfa5c`，同隔离规则与本地 PostgreSQL 16（55433）自测。
- **输出摘要 / Output summary**：重写 `env/app/ledger_svc.py`，创建 `env/app/observe.py`，更新 `env/app/main.py`，新增 `env/migrations/0001_init.{up,down}.sql`；`env/app/config.py` 沿用基线。自测记录：种子输出 `raw_rows=11/raw_batches=9/valid=4/cross_period=3/duplicate_batches=2`；reconcile 返回 `total_batches=9, accepted_count=4, rejected_count=5, accepted_amount_cents=179543, error_rate=5/9`；10 行结构化日志覆盖 4 类事件；迁移与 `env/init.sql` 列/约束一致且 down 可重复。
- **判分结果 / Grading result**：**PASS**，`45 passed in 1.47s`（与 `verifier/checks/solution_check.py` 使用的参考解用例一致；`verifier/run.sh` 中参考解全量 `solution_check` 为 50 passed，含 5 个交付物自检用例）。

## 结论

修订后 `TASK.md` 可由独立模型从零实现并通过全部 45 个实现判分用例（**PASS**）；试做 #1 的 3 个失败已定位为 2 处规格措辞歧义 + 1 处测试内部标记过严，均已在交付前修正并复验。
