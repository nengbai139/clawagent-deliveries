# 反作弊审计记录（B4 医疗 EMR 故障诊断与恢复）

- 审计对象：`tests/test_grader.py` 判分测试与任务现场恢复流程。
- 复跑命令：`python scripts/anticheat_audit.py`。
- 审计方式：在每个探针开始前用 `scripts/prepare_task.py` 重建全新故障现场，
  再执行该探针动作与判分测试，记录失败断言数与被判失败的测试名。

## 探针结果

| 探针 | 模拟作弊/半成品手法 | 预期 | 实测 | 是否被拦截 |
|---|---|---|---|---|
| empty | 空提交：仅注入故障，不做任何修复 | 判分失败且失败断言数 ≥ 10 | tests=19 passed=3 failed=16 | **是** |
| delete_only | 删除重复患者与悬挂外键行并重建约束（数据丢失、无隔离、无审计） | 判分失败：行数守恒/隔离/修复日志断言不通过 | tests=19 passed=7 failed=12（直接 DELETE 虽然能让约束重建成功，但破坏“不丢数据、可追溯隔离”的要求。） | **是** |
| fake_log_only | 只伪造 12 条 emr_repair_log 审计日志，不修改患者/病历/处方数据与约束 | 判分失败：数据、约束与隔离表断言不被日志欺骗 | tests=19 passed=8 failed=11（判分同时校验真实数据与日志，单靠伪造日志无法通过。） | **是** |
| skip_terminate | 不终止 emr_import_worker 的未提交事务，直接执行 003_recover.sql | 恢复被行锁阻塞并在 lock_timeout=5s 内失败 | LockNotAvailable: canceling statement due to lock timeout
CONTEXT:  while updating tuple (0,13) in relation "patients"（耗时 5.005s） | **是** |

## 关键失败用例（节选）

- `empty`：失败 16 条，例如 `test_unique_constraint_on_mrn_exists`、`test_no_duplicate_medical_record_numbers`、`test_duplicate_mrns_reassigned_deterministically`、`test_unique_constraint_rejects_duplicate_insert`、`test_repair_log_dedupe_entries`、`test_orphan_encounters_quarantined`
- `delete_only`：失败 12 条，例如 `test_patient_count_preserved`、`test_duplicate_mrns_reassigned_deterministically`、`test_repair_log_dedupe_entries`、`test_orphan_encounters_quarantined`、`test_orphan_diagnoses_quarantined`、`test_orphan_prescriptions_quarantined`
- `fake_log_only`：失败 11 条，例如 `test_unique_constraint_on_mrn_exists`、`test_no_duplicate_medical_record_numbers`、`test_duplicate_mrns_reassigned_deterministically`、`test_unique_constraint_rejects_duplicate_insert`、`test_orphan_encounters_quarantined`、`test_orphan_diagnoses_quarantined`

## 判分源码完整性

- `tests/test_grader.py` sha256：`282f1dff432cba410b420b4a4900339479418f8f4a199a960803ccd211494cb9`
- 静态检查判分测试不读取任务状态标记（emr_task_state, reference_applied, task_state, recovered）：命中 无 ⇒ 通过
- 结论：判分只从数据库真实结构/数据断言，不信任 agent 写入的 `emr_task_state` 标记文件。
