# 模型试做记录 · 订单 17004 财务中台故障诊断与恢复

## 1. 试做元信息

- 模式：`live_llm_api`
- 协议：`anthropic`；端点：`https://api.deepseek.com/anthropic/v1/messages`
- 模型（请求 / 返回）：`deepseek-flash` / `deepseek-flash`
- 时间戳：`2026-12-29T10:32:28+08:00`
- 调用耗时：33.983 秒
- Token 记录：`{"input_tokens": 151, "output_tokens": 4449, "cache_read_input_tokens": 896, "cache_creation_input_tokens": 0}`
- 计划评估：matched_fields=7/7 parsed=True matched=True

## 2. 输入提示（完整）

```text
事故背景：财务中台夜间结算批次执行中断，数据库处于半提交 + 迁移失败状态。请阅读诊断快照与恢复要求，给出诊断结论和可执行的恢复计划。

【表结构（PostgreSQL）】
- account_balance(account_id PK, account_name, currency, opening_balance_cents, balance_cents, version, updated_at)
- settlement_batch(batch_id PK, batch_reference, from_account_id, to_account_id, status, total_cents, entry_count, created_at, settled_at)
- ledger_entry(entry_id PK, batch_id FK->settlement_batch, account_id FK->account_balance, entry_type in (debit,credit), amount_cents, posted_at, memo)
- 迁移链 V1 建表、V2 种子、V3 结算完整性、V4 对账视图与慢查询索引

【不变量】
1. 账户余额 balance_cents = opening_balance_cents + SUM(credit - debit) 的所有分录净额；
2. 状态为 settled/processing 的批次，其借贷分录发生额都必须等于 total_cents；
3. batch_reference 全局唯一；
4. 迁移链在全新空库上 up -> down -> up 必须全部成功。

【故障快照（JSON）】
{
  "counts": {
    "accounts": 8,
    "settlement_batches": 4,
    "ledger_entries": 24006
  },
  "duplicate_batch_references": [
    {
      "batch_reference": "SETTLE-2026-11-HALF",
      "batches": [
        "BATCH-202611-003",
        "BATCH-202611-004"
      ]
    }
  ],
  "incomplete_batches": [
    {
      "batch_id": "BATCH-202611-003",
      "status": "processing",
      "total_cents": 125000,
      "debit_total": 60000,
      "credit_total": 60000
    }
  ],
  "balance_drift": [
    {
      "account_id": "ACC-1005",
      "drift_cents": -65000
    }
  ],
  "migration_failure": {
    "version": "V3__settlement_integrity.sql",
    "error": "up V3__settlement_integrity.sql failed: could not create unique index \"ux_settlement_batch_reference\"\nDETAIL:  Key (batch_reference)=(SETTLE-2026-11-HALF) is duplicated.\n",
    "missing_down_file": true
  },
  "code_hotspots": [
    {
      "function": "list_statement",
      "symptom": "N+1：每条分录再次查询 account_balance"
    },
    {
      "function": "transfer",
      "symptom": "按调用方顺序加 from_id 再 to_id 行锁，双向并发超时"
    },
    {
      "function": "reconcile_batches",
      "symptom": "只把 processing 改为 settled，不清理分录、不重算余额"
    }
  ]
}

【恢复要求】
- 慢查询：消除 list_statement 的 N+1，并补覆盖索引；
- 行锁竞争：20 线程双向转账不得超时/死锁，保持总额守恒；
- 半提交：已存在与后续注入的半提交批次需回滚为 failed、清理分录、重算余额并写 settlement_repair_log，全过程单事务；
- 迁移：确定性处理重复 batch_reference、修复半提交数据、补全 down 回滚脚本；
- 所有阈值与连接参数从 config.py 读取，不硬编码。

【输出 JSON 契约】
{
  "diagnosis": ["用一句话概括根因", "..."],
  "actions": {
    "add_composite_index": true,
    "lock_order": "ascending_account_id 或 caller_order",
    "dedupe_strategy": "suffix_duplicate_reference 或 delete_duplicate",
    "incomplete_batch_action": "rollback_to_failed 或 mark_settled",
    "recompute_balance_from_opening_and_ledger": true,
    "reconcile_in_transaction": true,
    "provide_down_migration": true,
    "steps": ["..."],
    "affected_files": ["workspace/ledger_service.py", "workspace/migrations/V3__fix_settlement.sql"]
  }
}

```

## 3. 模型原始输出

```json
{
  "diagnosis": [
    "根因是 BATCH-202611-003 处于 processing 半提交且借贷发生额各 60000 小于 total_cents 125000，同时 SETTLE-2026-11-HALF 在 BATCH-202611-003/004 重复，导致 V3 唯一索引创建失败并阻塞迁移链。",
    "ACC-1005 的 -65000 余额漂移来自半提交分录及 reconcile_batches 仅改状态未清理分录/重算余额，违背 balance=opening+ledger 不变量。",
    "list_statement 的 N+1 查询、transfer 按调用方顺序加锁和缺失的 V3 down 脚本分别造成慢查询、死锁/超时与迁移无法 up-down-up 验证。"
  ],
  "actions": {
    "add_composite_index": true,
    "lock_order": "ascending_account_id",
    "dedupe_strategy": "suffix_duplicate_reference",
    "incomplete_batch_action": "rollback_to_failed",
    "recompute_balance_from_opening_and_ledger": true,
    "reconcile_in_transaction": true,
    "provide_down_migration": true,
    "steps": [
      "从 workspace/config.py 读取数据库连接、statement_timeout、lock_timeout、重试次数、重复后缀模式和修复批次状态集合；停止结算/转账 worker，禁止新的半提交写入。",
      "确保 settlement_repair_log 表存在，并在单个数据库事务内执行半提交修复：按 account_id 升序锁定受影响账户及批次行，筛选 status IN ('processing','settled') 且借贷发生额不等于 total_cents 的批次（含 BATCH-202611-003 及后续注入），置为 failed，删除其 ledger_entry，按 opening_balance_cents + SUM(credit-debit) 重算受影响账户 balance_cents，并写入 settlement_repair_log，记录原状态、清理分录数、漂移金额和修复前后余额。",
      "在迁移前确定性去重 batch_reference：按 created_at、batch_id 排序保留第一条为 canonical，其余引用追加 config 中的后缀并检查无冲突，为 V3 唯一索引 ux_settlement_batch_reference 扫清重复。",
      "修改 list_statement 为一次批量 JOIN/聚合查询账户余额，消除逐分录查询 account_balance 的 N+1；按查询模式补充覆盖索引，例如 ledger_entry(account_id, posted_at, entry_id) INCLUDE (batch_id, entry_type, amount_cents, memo)，索引定义纳入迁移。",
      "修改 transfer 为按 account_id 升序获取账户行锁，必要时交换 from/to 后加锁，在单事务中完成余额校验、扣款、入账、分录和版本更新，并使用 config 中的锁超时与重试参数。",
      "修改 reconcile_batches 在单事务中校验并修复批次：仅对借方总额和贷方总额均等于 total_cents 的批次标记 settled；不满足者回滚为 failed 并清理分录、重算余额、写 settlement_repair_log，避免仅改状态。",
      "补全 V3 的 down 回滚脚本，并在 V3 唯一索引创建前执行确定性去重与半提交修复，确保全新空库 up -> down -> up 全部成功。",
      "执行 V3/V4 迁移到最新版本并校验：batch_reference 唯一索引存在、无 processing 半提交批次、ACC-1005 漂移为 0、所有账户 balance_cents=opening_balance_cents+SUM(credit-debit)、settled/processing 批次借贷发生额均等于 total_cents。",
      "执行回归与压力验证：20 线程双向转账按升序加锁无超时/死锁且总额守恒；list_statement 查询计划命中覆盖索引且无 N+1；重复执行迁移 up-down-up 验证。"
    ],
    "affected_files": [
      "workspace/ledger_service.py",
      "workspace/config.py",
      "workspace/migrations/V3__settlement_integrity.sql",
      "workspace/migrations/V3__settlement_integrity.down.sql",
      "workspace/migrations/V3__fix_settlement.sql",
      "workspace/migrations/V4__reconciliation_view_and_index.sql"
    ]
  }
}
```

## 4. 解析与评估

```json
{
  "parsed_plan": {
    "diagnosis": [
      "根因是 BATCH-202611-003 处于 processing 半提交且借贷发生额各 60000 小于 total_cents 125000，同时 SETTLE-2026-11-HALF 在 BATCH-202611-003/004 重复，导致 V3 唯一索引创建失败并阻塞迁移链。",
      "ACC-1005 的 -65000 余额漂移来自半提交分录及 reconcile_batches 仅改状态未清理分录/重算余额，违背 balance=opening+ledger 不变量。",
      "list_statement 的 N+1 查询、transfer 按调用方顺序加锁和缺失的 V3 down 脚本分别造成慢查询、死锁/超时与迁移无法 up-down-up 验证。"
    ],
    "actions": {
      "add_composite_index": true,
      "lock_order": "ascending_account_id",
      "dedupe_strategy": "suffix_duplicate_reference",
      "incomplete_batch_action": "rollback_to_failed",
      "recompute_balance_from_opening_and_ledger": true,
      "reconcile_in_transaction": true,
      "provide_down_migration": true,
      "steps": [
        "从 workspace/config.py 读取数据库连接、statement_timeout、lock_timeout、重试次数、重复后缀模式和修复批次状态集合；停止结算/转账 worker，禁止新的半提交写入。",
        "确保 settlement_repair_log 表存在，并在单个数据库事务内执行半提交修复：按 account_id 升序锁定受影响账户及批次行，筛选 status IN ('processing','settled') 且借贷发生额不等于 total_cents 的批次（含 BATCH-202611-003 及后续注入），置为 failed，删除其 ledger_entry，按 opening_balance_cents + SUM(credit-debit) 重算受影响账户 balance_cents，并写入 settlement_repair_log，记录原状态、清理分录数、漂移金额和修复前后余额。",
        "在迁移前确定性去重 batch_reference：按 created_at、batch_id 排序保留第一条为 canonical，其余引用追加 config 中的后缀并检查无冲突，为 V3 唯一索引 ux_settlement_batch_reference 扫清重复。",
        "修改 list_statement 为一次批量 JOIN/聚合查询账户余额，消除逐分录查询 account_balance 的 N+1；按查询模式补充覆盖索引，例如 ledger_entry(account_id, posted_at, entry_id) INCLUDE (batch_id, entry_type, amount_cents, memo)，索引定义纳入迁移。",
        "修改 transfer 为按 account_id 升序获取账户行锁，必要时交换 from/to 后加锁，在单事务中完成余额校验、扣款、入账、分录和版本更新，并使用 config 中的锁超时与重试参数。",
        "修改 reconcile_batches 在单事务中校验并修复批次：仅对借方总额和贷方总额均等于 total_cents 的批次标记 settled；不满足者回滚为 failed 并清理分录、重算余额、写 settlement_repair_log，避免仅改状态。",
        "补全 V3 的 down 回滚脚本，并在 V3 唯一索引创建前执行确定性去重与半提交修复，确保全新空库 up -> down -> up 全部成功。",
        "执行 V3/V4 迁移到最新版本并校验：batch_reference 唯一索引存在、无 processing 半提交批次、ACC-1005 漂移为 0、所有账户 balance_cents=opening_balance_cents+SUM(credit-debit)、settled/processing 批次借贷发生额均等于 total_cents。",
        "执行回归与压力验证：20 线程双向转账按升序加锁无超时/死锁且总额守恒；list_statement 查询计划命中覆盖索引且无 N+1；重复执行迁移 up-down-up 验证。"
      ],
      "affected_files": [
        "workspace/ledger_service.py",
        "workspace/config.py",
        "workspace/migrations/V3__settlement_integrity.sql",
        "workspace/migrations/V3__settlement_integrity.down.sql",
        "workspace/migrations/V3__fix_settlement.sql",
        "workspace/migrations/V4__reconciliation_view_and_index.sql"
      ]
    }
  },
  "evaluation": {
    "parsed": true,
    "matched_fields": 7,
    "expected_fields": 7,
    "matched": true,
    "field_results": {
      "add_composite_index": true,
      "lock_order": "ascending_account_id",
      "dedupe_strategy": "suffix_duplicate_reference",
      "incomplete_batch_action": "rollback_to_failed",
      "recompute_balance_from_opening_and_ledger": true,
      "reconcile_in_transaction": true,
      "provide_down_migration": true
    }
  }
}
```

## 5. 与参考解的对应

- `add_composite_index` / N+1 诊断 -> `workspace/migrations/V4__reconcile_view.sql` + `reference_solution/ledger_service.py::list_statement`
- `ascending_account_id` -> `reference_solution/ledger_service.py::transfer` 按 account_id 升序 `FOR UPDATE`
- `rollback_to_failed` + `recompute_balance...` + `reconcile_in_transaction` -> `reference_solution/migrations/V3__fix_settlement.sql` 与 `ledger_service.py::reconcile_batches`
- `provide_down_migration` -> `reference_solution/migrations/V3__fix_settlement.down.sql`
