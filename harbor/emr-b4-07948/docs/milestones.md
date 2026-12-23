# 里程碑拆解、依赖图与检查点

> 以下命令均在 `harbor/emr-b4-07948/` 目录执行（已安装 `requirements.txt` 依赖，
> 或使用 `docker compose` 容器；本地路径需要 PostgreSQL 14+ 服务端二进制或 `EMR_PG_DSN`）。

## 1. 依赖图

```mermaid
graph TD
    M1["M1 环境自举与 001 迁移"] --> M2["M2 确定性种子数据"]
    M2 --> M3["M3 三类故障注入与现场观测"]
    M3 --> M4["M4 参考解与 003 恢复/回滚"]
    M4 --> M5["M5 判分测试：参考解全绿/空提交失败"]
    M3 --> M5
    M5 --> M6["M6 变异测试（≥8 变异体，杀灭率 80%~<100%）"]
    M4 --> M6
    M6 --> M7["M7 模型试做与反作弊审计"]
    M5 --> M7
    M7 --> M8["M8 配置无硬编码扫描、来源授权与交付打包"]
```

## 2. 里程碑与可执行检查点

### M1 环境自举与 001 迁移（空库建表 + down 回滚）

- 检查点命令：
  ```bash
  python scripts/migrate.py reset
  python scripts/migrate.py up 001
  python -c "import sys; sys.path.insert(0,'scripts'); import db; c=db.connect(autocommit=True); print(sorted(r[0] for r in c.execute(\"select tablename from pg_tables where schemaname='public'\").fetchall()))"
  python scripts/migrate.py down 001
  ```
- 完成判据：`up 001` 输出 `up db/migrations/001_init.sql: 11 statements executed`；
  表列表为 9 张表（`patients/encounters/diagnoses/prescriptions/emr_repair_log/
  encounters_quarantine/diagnoses_quarantine/prescriptions_quarantine/emr_task_state`）；
  `down 001` 后 public schema 剩 0 张表。

### M2 确定性种子数据生成

- 检查点命令：
  ```bash
  python scripts/migrate.py reset
  python scripts/migrate.py up 001
  python scripts/seed_data.py
  ```
- 完成判据：输出 `seeded rows: {'patients': 12, 'encounters': 16, 'diagnoses': 20, 'prescriptions': 18}`；
  数据全部虚构（`虚构患者NN` / `1380000NNNN`），重复执行结果一致。

### M3 三类故障注入与现场观测

- 检查点命令：
  ```bash
  python scripts/prepare_task.py
  python scripts/inspect_state.py
  ```
- 完成判据：`prepared:` 输出含 `'lock_holder_ready': True`；`inspect_state.py` 输出中
  `duplicate_mrn_groups` 为 `MRN-0002[2,7] / MRN-0005[5,9,11] / MRN-0010[10,12,13]`，
  `orphan_counts` 为 `2/2/3`，`constraints` 为 `{}`，`stale_sessions` 恰有 1 条
  `application_name=emr_import_worker`、`state=idle in transaction`，`patient_7_lock_free=false`。

### M4 参考解与 003 恢复/回滚

- 检查点命令：
  ```bash
  python scripts/prepare_task.py
  python scripts/reference_solution.py
  python scripts/migrate.py down 003
  python scripts/inspect_state.py
  python scripts/migrate.py up 003
  EMR_SOLUTION=custom python -m pytest tests/test_grader.py -q
  ```
- 完成判据：参考解输出 `stale sessions` 中 `remaining: []`，恢复后计数
  `patients=13, encounters=16, diagnoses=20, prescriptions=18`、
  隔离 `2/2/3`、`repair_log_rows=12`；`down 003` 后回到故障态
  （`dups` 3 组、`constraints={}`、隔离全 0、`emr_repair_log=0`）；
  `up 003` 后再次恢复，判分输出 `19 passed`。

### M5 判分测试：参考解全绿、空提交失败

- 检查点命令：
  ```bash
  python scripts/verify_environment.py --quiet
  ```
- 完成判据：输出
  `ok=True tests=19 asserts=61 empty_failed=16 reference_passed=19`
  （判分测试 19 个、断言语句 61 条；空提交 16 条失败 ≥ 10；参考解 19/19 通过）。

### M6 变异测试（≥ 8 变异体，杀灭率 ≥ 80% 且 < 100%）

- 检查点命令：
  ```bash
  python scripts/run_mutation.py
  ```
- 完成判据：输出 `mutants=12 killed=11 survived=1 kill_rate=91.67%`；
  `tests/mutation_report.md` 列出 12 个变异体、注入位置（`tests/test_grader.py:<行>`）、
  杀死/存活结果与 M12 存活说明。

### M7 模型试做与反作弊审计

- 检查点命令：
  ```bash
  python scripts/anticheat_audit.py
  python -m pytest tests/test_deliverables.py::test_acceptance_criterion_5_model_trial_and_anticheat_audit_complete -q
  ```
- 完成判据：反作弊探针全部被拦截：`empty` 16 failed、`delete_only` 12 failed、
  `fake_log_only` 11 failed、`skip_terminate` 在 `lock_timeout=5s` 内抛
  `LockNotAvailable`；`grader_integrity: True`、`audit_ok: True`；
  `tests/test_deliverables.py` 的验收标准 5 用例通过。
- 复跑模型试做（需模型端点/密钥，或 `--offline-baseline` 跑确定性基线）：
  ```bash
  python scripts/run_ai_trial.py
  ```
  本次实测见 `audit/ai_trial.md`（模型 `deepseek-flash`，19/19 通过，input 1116 / output 552 tokens）。

### M8 配置无硬编码扫描、来源授权与交付打包

- 检查点命令：
  ```bash
  python scripts/config_scan.py
  python -m pytest tests/test_deliverables.py -q
  ```
- 完成判据：`config_scan.py` 输出 `"ok": true` 且 `"violations": []`
  （连接串/端口/锁会话名默认值仅存在于 `scripts/config.py`）；
  `test_deliverables.py` 全部通过（验收标准 1~6 逐条对应文件/报告均存在且一致）。

## 3. 时间戳 / 等待时长 / Token 记录表

| 阶段 | 时间戳（UTC+8，2026-12-23） | 等待/耗时 | Token / 说明 | 证据文件 |
|---|---|---|---|---|
| M1/M2/M4 迁移 up/down 终端验证 | 09:29:xx | 11~20 statements，即时完成 | 001 down 后 0 表；003 回滚后 `19 passed` | 终端输出（见 `docs/orders/16961.md`） |
| M3 任务现场准备 | 09:26:26 起 | 0.32~0.97s（含锁持有者就绪握手） | `lock_holder_ready=true` | `audit/verification_summary.json` |
| M4 参考解恢复 | 09:27:xx 起 | solve 0.05s；终止陈旧会话等待 0.007~0.011s | `003_recover.sql` 18 statements | `audit/verification_summary.json` |
| M7 反作弊探针 | 09:28:02 | `skip_terminate` 等待锁超时 5.005s；其余各约 0.67~0.68s | 4 个探针全部被拦截 | `audit/anticheat_summary.json` |
| M7 模型试做 | 09:28:14 | 调用耗时 2.05s | input 1116 / output 552 tokens | `audit/ai_trial.md` |
| M6 变异测试 | 09:30:06 | 单个变异体 0.23~0.28s，共 12 个 | 11 killed / 1 survived | `tests/mutation_report.md` |
| M5 判分（空提交 / 参考解） | 09:30:33 | 0.26s / 0.34s；端到端合计 1.998s | 19 tests / 61 asserts | `audit/verification_summary.json` |
