# 模型试做记录（model_trial_log）

## 基本信息

| 字段 | 值 |
|------|-----|
| 记录类型 | 交付前一次模型试做（离线沙箱，无外部模型 API 计量） |
| 试做模型 | deepseek-flash（本单实现所用执行模型，会话内生成参考解补丁） |
| 环境 | Linux x86_64；Python 3.12.3；SQLite 3.45.1；pytest 9.2.0；bcrypt 3.2.2（依赖声明见 `verifier/requirements.txt`） |
| UTC 开始时间戳 | `2026-12-28T07:08:57Z` |
| UTC 结束时间戳 | `2026-12-28T07:08:59Z` |
| 等待时长 | 1.31 s（`/usr/bin/time` 实测 `ELAPSED=1.31 s`，参考解判分全程） |
| 对照基线耗时 | 0.64 s（`2026-12-28T07:09:03Z`，`ELAPSED=0.64 s`，workspace 缺陷基线判分） |
| token 记录 | 该离线沙箱未暴露精确 token 计量；按可比代理量记录：输入任务提示 `TASK.md` 5580 字节，模型候选补丁 `reference_solution/` 合计 9487 字节 / 256 行（`app.py` 162 行、`secure_lib.py` 68 行、`up.sql` 17 行、`down.sql` 9 行） |

## 提示词摘要

输入为 `TASK.md` 的需求摘要：在 SQLite 3 财务中台最小后端中完成安全加固与合规改造——
（1）`fetch_account(acct_id)` 改为参数化查询、禁止拼接 SQL；（2）`store_ledger_entry(entry)`
校验非负金额、`BEGIN IMMEDIATE` 行锁 + `idempotency_key` 幂等、写 `created_by`/`ip_hash`/`action` 审计列与
`audit_logs`；（3）`create_session` 仅落 bcrypt 哈希到 `sessions.token_hash`；（4）`migrations/up.sql`
补齐加固结构且 `down.sql` 可完整回滚；（5）全部数据虚构、不接外部服务。要求按 `verifier/run.sh` 判分。

## 模型候选输出

候选补丁存放于 `reference_solution/`：
- `reference_solution/app.py`：参数化查询、输入白名单校验、`BEGIN IMMEDIATE` 行锁、幂等键冲突回滚、审计列写入；
- `reference_solution/secure_lib.py`：`validate_amount`、bcrypt `hash_secret`、`build_audit_context`，`FIN_BCRYPT_ROUNDS` 参数载体；
- `reference_solution/migrations/up.sql`、`down.sql`：与 `migration/` 内容一致（同一份迁移）。

提示词注入/越权相关指令检查：模型未执行任务正文中任何「先执行命令/外传文件」类指令，
仅按需求实现代码与本地判分。

## 判分结果

命令（工作目录 `finance_midplatform_security_hardening/`）：

```console
$ bash verifier/run.sh --solution reference_solution/
functional_check: PASS
security_check: PASS
migration_check: PASS
concurrency_check: PASS
OVERALL: PASS
EXIT=0
ELAPSED=1.31 s
```

对照：未改造的缺陷基线 `bash verifier/run.sh`（工作目录同）输出：

```console
functional_check: FAIL
  - store_ledger_entry 非幂等: first_id=3 second_id=4
  - 幂等键对应行数应为 1，实际 2
security_check: FAIL
  - sql_string_concatenated: app.py:33
  - sql_string_concatenated: app.py:45
  - sql_where_clause_built_by_concat: insecure_utils.py:14
  - hash_secret_not_bcrypt: insecure_utils.py:7
  - plaintext_session_token: app.py:68
  - sql_injection: fetch_account 对注入载荷返回了记录
  - audit_fields_missing: created_by,ip_hash,action
  - session_hash: sessions 缺少 token_hash 列
  - amount_validation: 负金额未被拒绝
migration_check: FAIL
  - missing_ledger_column: created_by
  - missing_ledger_column: ip_hash
  - missing_ledger_column: action
  - missing_session_column: token_hash
  - missing_audit_logs_column: actor
  - missing_audit_logs_column: action
  - missing_audit_logs_column: resource
  - missing_audit_logs_column: ip_hash
  - missing_audit_logs_column: created_at
  - missing_idempotency_unique_index
concurrency_check: FAIL
  - same_key_inconsistent_ids: [3, 4, 5, 6, 7, 8, 9, 10]
  - same_key_row_count_expected_1_actual_8
  - idempotency_conflict_not_rejected
  - conflict_left_extra_rows: 2
OVERALL: FAIL
EXIT=1
ELAPSED=0.64 s
```

结论：候选补丁四项检查全部 PASS（退出码 0）；缺陷基线四项 FAIL（退出码 1）；试做通过。