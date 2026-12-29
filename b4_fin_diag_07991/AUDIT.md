# 交付前模型试做与反作弊审计记录（订单 17004 · 财务中台故障诊断与恢复）

## 1. 模型试做

- 试做时间戳：`2026-12-29T10:32:28+08:00`
- 模式：`live_llm_api`（Anthropic Messages 协议，端点 `https://api.deepseek.com/anthropic/v1/messages`）
- 模型（请求 / 返回）：`deepseek-flash` / `deepseek-flash`
- 调用耗时：`33.983` 秒（等待响应期间无重试）
- Token 记录（API usage 原始字段）：
  `{"input_tokens": 151, "output_tokens": 4449, "cache_read_input_tokens": 896, "cache_creation_input_tokens": 0}`
- 输入：`scripts/run_ai_trial.py::build_snapshot()` 从全新空库重放 `workspace/` 迁移后采集的故障快照
  （重复 `batch_reference`、不完整批次 `BATCH-202611-003`、`ACC-1005` drift=-65000、
  V3 迁移失败错误与缺失 down 文件、三个代码热点）。
- 输出与评估：模型返回 JSON 诊断 + 恢复计划，7/7 契约字段匹配
  （`add_composite_index=true`、`lock_order=ascending_account_id`、
  `dedupe_strategy=suffix_duplicate_reference`、`incomplete_batch_action=rollback_to_failed`、
  `recompute_balance_from_opening_and_ledger=true`、`reconcile_in_transaction=true`、
  `provide_down_migration=true`）。
- 完整输入提示、原始响应与解析结果：`audit/ai_trial_raw.json`、`audit/ai_trial.md`。
- 模型建议与参考解对应：N+1/索引 → `reference_solution/ledger_service.py::list_statement` +
  `workspace/migrations/V4__reconcile_view.sql`；升序锁 → `transfer`；单事务回滚 +
  余额重算 + 迁移 down → `reference_solution/migrations/V3__fix_settlement.sql/.down.sql` 与
  `ledger_service.py::reconcile_batches`。参考解实测 100/100 通过（见 §3）。

## 2. 反作弊审计

执行命令：`python scripts/anti_cheat_audit.py`
（原始输出落盘于 `audit/anti_cheat_report.json`）。

```console
$ python scripts/anti_cheat_audit.py
passed=true checks_total=8 checks_failed=0 findings=[]
```

| # | 检查项 | 结果 | 详情 |
|---|---|---|---|
| 1 | `weights_sum_100` | passed | 五项权重 `10+20+20+25+25=100` |
| 2 | `score_derived_not_hardcoded` | passed | 总分由 checks 累加；无 100/0 常量短路 |
| 3 | `empty_baseline_is_untouched_workspace` | passed | 空提交副本 ledger 哈希与 workspace 相同，V3 仅原故障文件 |
| 4 | `reference_overlay_replaces_v3_and_service` | passed | 参考基线 V3 被替换为 fix + down，ledger_service 含 JOIN |
| 5 | `workspace_has_no_grader_hooks` | passed | workspace 无 reference_solution / verifier / 测试夹具引用，hits=[] |
| 6 | `seed_data_is_synthetic` | passed | 种子无邮箱 / 18 位身份证 / 11 位手机号，pii_hits=[] |
| 7 | `verifier_ignores_submitted_verdict_files` | passed | 不读 result.json/score.json 等自报结果，无字面量 passed=True |
| 8 | `thresholds_loaded_from_config` | passed | P95/条数/锁超时/线程数均从 config settings 读取 |

结论：`findings=[]`，反作弊审计通过。

配置硬编码 AST 扫描：执行 `python scripts/config_scan.py`，输出
`{"ok": true, "scanned_python_files": 18, "violations": []}`，证明连接串/端口/阈值默认值
未散落在 `workspace/config.py` 之外（原始输出见 `docs/orders/17004.md` §5）。

## 3. 试做后实测基线（同一环境）

```console
$ python scripts/verify_environment.py
{
  "empty_score": 0,
  "reference_score": 100,
  "empty_failed_checks": 5,
  "reference_passed_checks": 5,
  "empty_elapsed_ms": 6371.8,
  "reference_elapsed_ms": 1582.2,
  "ok": true
}
```

关键指标（原始明细 `audit/verification_summary.json`）：

- 空提交：总分 0；五项全失败（V3 迁移在重复 `batch_reference` 处失败；慢查询 P95 145.92ms > 50ms；
  并发 200 次转账 198 次 lock_timeout；半提交表/修复日志缺失；迁移 down 文件缺失）。
- 参考解：总分 100；慢查询 P95 6.31ms（≤50ms，2000 行）；20 线程×10 轮 200 次转账
  0 超时/0 死锁、总余额守恒 379,994,300→379,994,300，耗时 362.1ms；初始 drift=[]，
  注入新半提交批次后修复 count=1、drift=[]、repair_log=1；迁移 up→down→up 全通过。

## 4. 变异测试记录（偏差说明）

执行 `pytest test/mutation_test.py -q`（或 `python test/mutation_test.py`）：
`mutation_report.txt` 记录 `total=8 killed=8 survived=0 kill_rate=100.00% threshold=80% passed=True`，
覆盖算术反转、删除语句、返回替换、条件取反四类算子各 2 个。

偏差说明：投标方案提到 `mutmut`；本环境因判分测试依赖 PostgreSQL 集成夹具，改用仓内
确定性变异运行器（`test/mutation_test.py`，与 mutmut 同类四类算子，每个变异体在隔离 workspace
副本执行集成测试并记录 killed_by），以满足「变异测试验证并附结果」的验收口径；未伪造 mutmut 输出。
