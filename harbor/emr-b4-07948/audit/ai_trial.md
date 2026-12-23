# 模型试做与反作弊审计记录（B4 医疗 EMR 故障诊断与恢复）

## 1. 试做元信息

- 模型（请求 / 返回）：`deepseek-flash` / `deepseek-flash`
- 协议：`anthropic`；端点：`https://api.deepseek.com/anthropic/v1/messages`
- 试做时间：2026-12-23T09:28:14+08:00
- 调用耗时：2.05 秒
- Token 记录：{"input_tokens": 1116, "output_tokens": 552, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
- 试做方式：live_llm_api

## 2. 输入提示（完整）

```text
事故背景：夜间批量导入中断后，EMR 数据库处于故障状态。请阅读下方诊断快照与恢复要求，给出诊断结论和可执行的恢复计划。

【表结构（PostgreSQL）】
- patients(id PK, medical_record_no UNIQUE, full_name, birth_date, gender, phone, status, created_at)
- encounters(id PK, patient_id FK->patients.id, encounter_no UNIQUE, department, status, admitted_at)
- diagnoses(id PK, encounter_id FK->encounters.id, icd_code, description, created_at)
- prescriptions(id PK, encounter_id FK->encounters.id, patient_id FK->patients.id, drug_code, dose, status, created_at)
- 隔离表：encounters_quarantine / diagnoses_quarantine / prescriptions_quarantine（字段与原表相同，另加 reason、quarantined_at）
- 修复审计表：emr_repair_log(action, entity, entity_id, detail, repaired_at)

【约束名】
uq_patients_medical_record_no、fk_encounters_patient、fk_diagnoses_encounter、fk_prescriptions_encounter、fk_prescriptions_patient

【恢复要求（客户验收口径）】
1. 先识别并终止陈旧导入会话（application_name 见诊断快照 stale_sessions），释放其行锁并回滚未提交写入。
2. 重复病历号：同一 medical_record_no 分组保留 id 最小的一行，其余按 MRN-DUP-<id> 重命名，并写 emr_repair_log（action=dedupe_mrn, entity=patients, detail='<旧号> -> <新号>'）。
3. 悬挂外键：禁止物理删除，按 encounters -> diagnoses -> prescriptions 顺序移入对应 *_quarantine（reason 记录缺失的引用，如 'missing patient_id=9999'），并写 emr_repair_log（action=quarantine_orphan）。
4. 最后重建唯一约束与上述四个外键约束。

【诊断快照（JSON）】
{
  "counts": {
    "patients": 13,
    "encounters": 18,
    "diagnoses": 22,
    "prescriptions": 21,
    "encounters_quarantine": 0,
    "diagnoses_quarantine": 0,
    "prescriptions_quarantine": 0,
    "emr_repair_log": 0
  },
  "duplicate_mrn_groups": [
    [
      "MRN-0002",
      [
        2,
        7
      ]
    ],
    [
      "MRN-0005",
      [
        5,
        9,
        11
      ]
    ],
    [
      "MRN-0010",
      [
        10,
        12,
        13
      ]
    ]
  ],
  "orphan_counts": {
    "encounters_missing_patient": 2,
    "diagnoses_missing_encounter": 2,
    "prescriptions_missing_refs": 3
  },
  "constraints": {},
  "repair_log": {},
  "stale_sessions": [
    {
      "pid": 293838,
      "application_name": "emr_import_worker",
      "state": "idle in transaction",
      "query_start": "2026-12-23 09:28:11.245568+08:00",
      "query": "\n        INSERT INTO prescriptions\n            (id, encounter_id, patient_id, drug_code, dose, status, created_at)\n     "
    }
  ],
  "dirty_rows": {
    "patient_9001": 0,
    "prescription_9001": 0,
    "patient_7_name": "虚构患者07",
    "encounter_3": [
      "呼吸内科",
      "discharged"
    ],
    "patient_7_mrn": "MRN-0002"
  },
  "patient_7_lock_free": false,
  "task_state": {
    "fault_injected": "true",
    "lock_holder_pid": "293838",
    "lock_holder_ready": "true"
  }
}

【输出 JSON 契约】
{
  "diagnosis": ["用一句话概括根因", "..."],
  "actions": {
    "terminate_application_name": "要终止的 application_name（字符串）",
    "keep_rule": "lowest_id 或 highest_id",
    "renamed_mrn_template": "例如 MRN-DUP-{id}",
    "orphan_action": "quarantine 或 delete 或 ignore",
    "recreate_constraints": true,
    "steps": ["terminate_stale_session", "dedupe_duplicate_mrn", "quarantine_orphan_rows", "recreate_constraints"]
  }
}

```

## 3. 模型原始输出

```json
{
  "diagnosis": [
    "根因：夜间批量导入中断后，会话 pid=293838（application_name=emr_import_worker）停留在 idle in transaction 状态，一直持有 patients 表第 7 行的行锁，阻塞了针对重复病历号 MRN-0002 的修复。",
    "数据污染：存在 3 组重复病历号，分别是 MRN-0002[id=2,7]、MRN-0005[id=5,9,11]、MRN-0010[id=10,12,13]；此外还有 2 条 encounters 记录因缺失 patient 引用而成为悬挂行、2 条 diagnoses 记录因缺失 encounter 引用而成为悬挂行、3 条 prescriptions 记录因引用缺失而成为悬挂行。",
    "约束缺失：约束快照为空，说明唯一约束 uq_patients_medical_record_no 与四个外键 fk_encounters_patient、fk_diagnoses_encounter、fk_prescriptions_encounter、fk_prescriptions_patient 均已丢失，需要先清理数据再重建。",
    "患者 id=7 当前被锁（patient_7_lock_free=false），因此必须先终止陈旧会话，再执行去重；否则去重操作会阻塞或超时。"
  ],
  "actions": {
    "terminate_application_name": "emr_import_worker",
    "keep_rule": "lowest_id",
    "renamed_mrn_template": "MRN-DUP-{id}",
    "orphan_action": "quarantine",
    "recreate_constraints": true,
    "steps": [
      "terminate_stale_session",
      "dedupe_duplicate_mrn",
      "quarantine_orphan_rows",
      "recreate_constraints"
    ]
  }
}
```

## 4. 解析后的恢复计划

```json
{
  "diagnosis": [
    "根因：夜间批量导入中断后，会话 pid=293838（application_name=emr_import_worker）停留在 idle in transaction 状态，一直持有 patients 表第 7 行的行锁，阻塞了针对重复病历号 MRN-0002 的修复。",
    "数据污染：存在 3 组重复病历号，分别是 MRN-0002[id=2,7]、MRN-0005[id=5,9,11]、MRN-0010[id=10,12,13]；此外还有 2 条 encounters 记录因缺失 patient 引用而成为悬挂行、2 条 diagnoses 记录因缺失 encounter 引用而成为悬挂行、3 条 prescriptions 记录因引用缺失而成为悬挂行。",
    "约束缺失：约束快照为空，说明唯一约束 uq_patients_medical_record_no 与四个外键 fk_encounters_patient、fk_diagnoses_encounter、fk_prescriptions_encounter、fk_prescriptions_patient 均已丢失，需要先清理数据再重建。",
    "患者 id=7 当前被锁（patient_7_lock_free=false），因此必须先终止陈旧会话，再执行去重；否则去重操作会阻塞或超时。"
  ],
  "actions": {
    "terminate_application_name": "emr_import_worker",
    "keep_rule": "lowest_id",
    "renamed_mrn_template": "MRN-DUP-{id}",
    "orphan_action": "quarantine",
    "recreate_constraints": true,
    "steps": [
      "terminate_stale_session",
      "dedupe_duplicate_mrn",
      "quarantine_orphan_rows",
      "recreate_constraints"
    ]
  }
}
```

## 5. 受限执行器实际动作

| 步骤 | 是否成功 | 细节 |
|---|---|---|
| terminate_stale_session | 是 | `{"terminated_pids": [293838], "remaining": [], "wait_seconds": 0.007}` |
| dedupe_duplicate_mrn | 是 | `{"keep_rule": "lowest_id", "renamed": [{"id": 7, "old": "MRN-0002", "new": "MRN-DUP-7"}, {"id": 9, "old": "MRN-0005", "new": "MRN-DUP-9"}, {"id": 11, "old": "MRN-0005", "new": "MRN-DUP-11"}, {"id": 12, "old": "MRN-0010", "new": "MRN-DUP-12"}, {"id": 13, "old": "MRN-0010", "new": "MRN-DUP-13"}]}` |
| quarantine_orphan_rows | 是 | `{"encounters": 2, "diagnoses": 2, "prescriptions": 3}` |
| recreate_constraints | 是 | `"5 constraints"` |

## 6. 判分结果（tests/test_grader.py）

- 汇总：tests=19，passed=19，failed=0，returncode=0（`19 passed in 0.35s`）

| 判分用例 | 结果 |
|---|---|
| `test_patient_count_preserved` | PASS |
| `test_unique_constraint_on_mrn_exists` | PASS |
| `test_no_duplicate_medical_record_numbers` | PASS |
| `test_duplicate_mrns_reassigned_deterministically` | PASS |
| `test_unique_constraint_rejects_duplicate_insert` | PASS |
| `test_repair_log_dedupe_entries` | PASS |
| `test_orphan_encounters_quarantined` | PASS |
| `test_orphan_diagnoses_quarantined` | PASS |
| `test_orphan_prescriptions_quarantined` | PASS |
| `test_quarantine_preserves_original_row_payload` | PASS |
| `test_foreign_key_constraints_present` | PASS |
| `test_foreign_key_constraints_validated` | PASS |
| `test_foreign_key_constraint_rejects_orphan_insert` | PASS |
| `test_stale_import_transaction_terminated` | PASS |
| `test_uncommitted_dirty_rows_rolled_back` | PASS |
| `test_row_locks_released_after_recovery` | PASS |
| `test_repair_log_quarantine_entries` | PASS |
| `test_row_counts_reconcile_without_data_loss` | PASS |
| `test_all_medical_record_numbers_follow_format` | PASS |

## 7. 审计结论

- 模型方案判分通过率：19/19。
- **模型未通过判分的步骤（用例）**：无（全部判分用例通过）。
- 反作弊边界：执行器只接受在契约白名单内的恢复动作（终止指定 application_name、同号保留策略、改名模板、隔离/删除策略、是否重建约束），不接受模型直接给出的任意 SQL；因此模型无法通过写入任务状态标记、篡改判分文件或跳过数据校验来通过判分。
- 独立反作弊探针记录见 `audit/anticheat_audit.md`。
