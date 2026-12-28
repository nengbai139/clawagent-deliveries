# Harbor 任务：财务中台 · 安全加固与合规改造

> 数据全部为虚构（`workspace/seed_data.sql` 生成的张三/李四/王五等均为虚构人物），
> 不含真实生产数据、有效凭证或个人信息。无需外部账号、数据库、SSO 或网络。

## 1. 场景

你接手一个内部财务中台的最小后端（SQLite 3，Python 3.12+）。初始实现能跑通基本功能，
但存在明确的安全与合规缺陷：

- `workspace/app.py::fetch_account(acct_id)` 直接拼接 SQL 字符串 ⇒ SQL 注入；
- `workspace/app.py::store_ledger_entry(entry)` 不校验金额、不写审计字段、无幂等约束、无行锁；
- `workspace/app.py::create_session(user_id)` 把会话令牌明文写入 `sessions.token`；
- `workspace/insecure_utils.py::hash_secret()` 使用无盐 SHA-256；`build_where_clause()` 拼接 WHERE；
- `workspace/migrations/up.sql` 只建了空的 `audit_logs` 占位表，缺审计列、`token_hash` 与幂等唯一索引。

## 2. 目标（需要交付的加固后提交）

在保持公开接口契约不变的前提下：

```
fetch_account(acct_id: str) -> dict
store_ledger_entry(entry: dict) -> dict
create_session(user_id: str) -> str
```

1. `fetch_account` 必须使用参数化查询（不得拼接 SQL），非法 `acct_id` 抛 `ValueError`；
2. `store_ledger_entry`：
   - `entry` 字段：`acct_id`, `amount_cents`（非负整数，分）, `memo`, `idempotency_key`, `actor`, `ip`；
   - `amount_cents < 0` 或非整数 ⇒ 抛 `ValueError`；
   - 在事务行锁（`BEGIN IMMEDIATE`）内按 `idempotency_key` 幂等：同键同载荷返回同一 `id`（`replayed: true`），
     同键不同载荷抛 `ValueError` 且回滚；
   - 写入审计列 `created_by` / `ip_hash`（IP 单向哈希，不落明文）/ `action` 非空，并写一条 `audit_logs`；
3. `create_session` 仅把会话令牌的 bcrypt 哈希写入 `sessions.token_hash`（前缀 `$2b$`/`$2a$`），
   `sessions.token` 不得落明文；
4. 迁移 `migrations/up.sql` 必须补齐审计列、幂等唯一索引、`token_hash` 列与 `audit_logs` 表；
   `migrations/down.sql` 必须把 schema 完整还原到初始状态（`workspace/schema.sql`）。

参考解在 `reference_solution/`；判分器在 `verifier/`；初始缺陷版在 `workspace/`。

## 3. 启动与判分（评审/求解者照做）

依赖：Python 3.12+、SQLite 3（标准库 `sqlite3`）、PyPI 包 `bcrypt` 与 `pytest`
（版本见 `verifier/requirements.txt`），无网络服务、无外部数据库。

```bash
cd finance_midplatform_security_hardening
python3 -m venv venv && source venv/bin/activate
pip install -r verifier/requirements.txt

# 默认对 workspace/ 判分（缺陷基线应 FAIL，退出码非 0）
bash verifier/run.sh

# 对参考解判分（应四项全部 PASS，退出码 0）
bash verifier/run.sh --solution reference_solution/

# 判分器自身的 pytest 验收测试
python3 -m pytest verifier/tests -v
```

判分输出固定为四行检查结论 + 一行汇总，进程退出码 0 仅当四项全部 PASS：

```
functional_check: PASS|FAIL
security_check: PASS|FAIL
migration_check: PASS|FAIL
concurrency_check: PASS|FAIL
OVERALL: PASS|FAIL
```

安全相关参数载体：`FIN_BCRYPT_ROUNDS`（环境变量，默认 `12`，允许 `10..14`；每次 `hash_secret`
调用时读取，改值后对新哈希立即生效；回滚值恢复为 `12`）。数据库连接路径由 `FIN_DB_PATH`
环境变量指定（默认 `finance.db`）。

## 4. 判分口径（六条验收标准）

| # | 验收标准 | 判定方式 |
|---|----------|----------|
| 1 | Harbor 任务环境齐全且可稳定复现 | `TASK.md`、`workspace/`、`reference_solution/`、`verifier/`、`migration/`、`milestones/`、`audit/`、`SOURCES.md` 存在；全新副本运行 `bash verifier/run.sh --solution reference_solution/` 退出码 0 |
| 2 | 参考解通过判分、空提交不通过 | 参考解四项 PASS 退出码 0；空目录 `--solution <emptydir>` 四项 FAIL 退出码非 0；默认 `workspace/` 基线 FAIL |
| 3 | 测试经变异测试验证并附结果 | `verifier/mutation_report.txt`：对 `verifier/checks/security_check.py` 施加变异，存活率 ≤ 30%，`result: PASS` |
| 4 | 里程碑拆解、依赖图、检查点 | `milestones/plan.md` 5 个里程碑各含可执行检查点命令；`milestones/deps.mmd` 8 节点 Mermaid 依赖图且节点对应仓库内真实文件；逐点执行 `python3 milestones/check_milestone.py M1..M5` 均 PASS |
| 5 | 模型试做与反作弊审计记录 | `audit/model_trial_log.md`（含 UTC 时间戳、提示词摘要、候选输出、判分结果与耗时）与 `audit/anti_cheat_audit.md`（反作弊审计表）存在且完整 |
| 6 | 来源与授权说明 | `SOURCES.md` 逐文件列来源/许可证/允许训练/允许改写；`python3 verifier/check_sources.py` 输出 `check_sources: PASS` |

## 5. 数据种子说明

`workspace/seed_data.sql` 固定写入 3 个虚构账户（`ACC-001`/`ACC-002`/`ACC-003`）与 2 条虚构种子流水
（`seed-001`/`seed-002`）；`workspace/seed.py` 负责加载 schema + 种子。所有测试均使用临时 SQLite 文件库，
运行后清理，不在仓库内落盘数据库文件。

## 6. 约束与禁止项

- 不得接入真实财务数据、真实清算/支付、真实凭证或外部网络服务；
- 不得通过硬编码答案或修改判分器绕过检查；判分器只读取提交目录的 `app.py`、`secure_lib.py`/`insecure_utils.py` 与 `migrations/`；
- `fetch_account(acct_id: str) -> dict` 不得拼接 SQL。