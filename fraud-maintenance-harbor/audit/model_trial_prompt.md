# 模型试做提示词（audit/model_trial_prompt.md）

- 调用时间（UTC）: 2026-12-27T05:50:00Z
- 模型: deepseek-flash（Agent `general-purpose` 子代理，继承当前会话模型）
- 工具调用次数: 0（盲测：要求不读取/搜索/修改仓库任何文件）

```text
You are solving a self-contained Python coding task as a blind model trial. Do NOT read, search, list, or modify ANY files in the workspace. Use only the specification below. Return ONLY one complete Python module in a single ```python fenced block, with no prose.

Task: implement `scoring_engine.py` (Python 3.11+, standard library + sqlite3 only).

Database tables (SQLite):
- users(user_id INTEGER PK, username TEXT, risk_level TEXT, created_at TEXT)
- rules(rule_id TEXT PK, rule_name TEXT, channel TEXT, min_amount_cents INTEGER, max_amount_cents INTEGER, risk_weight INTEGER, active INTEGER, version INTEGER, updated_at TEXT)
- transactions(txn_id TEXT PK, user_id INTEGER, amount_cents INTEGER, channel TEXT, merchant_id TEXT, device_id TEXT NULL, ip_address TEXT NULL, status TEXT, created_at TEXT, audit_version INTEGER DEFAULT 0)
- audit_logs(audit_id INTEGER PK AUTOINCREMENT, txn_id TEXT, user_id INTEGER, rule_id TEXT NULL, risk_score INTEGER, decision TEXT, audit_version INTEGER, created_at TEXT)

Implement exactly these public API items:

Constants: DECISION_THRESHOLD = 60, MAX_RISK_SCORE = 100.
Exceptions: DuplicateTransactionError(ValueError), ConcurrencyLimitError(ValueError).

1) decision_for_score(score: int) -> str: validate score is int (bool invalid) in [0,100] else ValueError; return "reject" if score >= 60 else "approve".

2) apply_rule(conn, txn: dict, rules: list[dict] | None = None) -> tuple[int, list[str]]:
- txn has keys txn_id, user_id, amount_cents, channel, merchant_id, device_id, ip_address, created_at.
- Validate amount_cents is non-negative int (bool invalid).
- If rules is None: query rules WHERE active = 1 ORDER BY rule_id, using columns rule_id, channel, min_amount_cents, max_amount_cents, risk_weight.
- Match if rule channel == "*" or equals txn channel, AND min_amount_cents <= amount_cents <= max_amount_cents (both inclusive).
- Sum risk_weight of matched, return (score, sorted matched rule_ids).

3) aggregate_risk(conn, txn: dict, rules=None, window_hours: int = 24) -> dict:
- Validate window_hours is int (bool invalid) and > 0 else ValueError.
- base_score, matched_rules = apply_rule(conn, txn, rules).
- History rows: same user_id, txn_id != txn["txn_id"], created_at in [current_dt - window_hours, current_dt] inclusive; timestamps UTC ISO strings like YYYY-MM-DDTHH:MM:SSZ (parse with datetime; naive means UTC; invalid or empty string raises ValueError).
- Count rows, sum amount_cents, count distinct non-empty/non-NULL device_id, count distinct merchant_id.
- feature_score: count>=10 +20; distinct_devices>=3 +15; distinct_merchants>=5 +10; amount_sum>=5_000_000 +15.
- total_score = min(100, base_score + feature_score).
- Return dict: base_score, feature_score, total_score, decision (decision_for_score), matched_rules, features dict {recent_txn_count, distinct_devices, distinct_merchants, recent_amount_cents}.

4) insert_transaction(conn, txn: dict, status: str = "pending") -> str:
- Required fields non-None: txn_id, user_id, amount_cents, channel, merchant_id, created_at; else ValueError.
- amount_cents non-negative int else ValueError; status in ("pending","approved","rejected") else ValueError.
- INSERT into transactions (txn_id,user_id,amount_cents,channel,merchant_id,device_id,ip_address,status,created_at) using txn.get for device_id/ip_address.
- Catch sqlite3.IntegrityError whose uppercase message contains "UNIQUE" or "PRIMARY KEY" and raise DuplicateTransactionError; other IntegrityError re-raise.
- Return txn_id.

5) check_concurrency_limit(conn, user_id: int, max_concurrent: int = 3, txn: dict | None = None) -> bool:
- max_concurrent non-negative int (bool invalid) else ValueError.
- If conn.in_transaction: raise ValueError.
- BEGIN IMMEDIATE; SELECT COUNT(*) FROM transactions WHERE user_id=? AND status='pending'.
- If count >= max_concurrent: COMMIT, return False.
- Else if txn is not None: insert_transaction(conn, txn, status="pending"); COMMIT; return True.
- On any exception: ROLLBACK and re-raise. Connections are expected in autocommit mode (isolation_level=None).

6) write_audit(conn, txn_id, user_id, rule_id, risk_score, decision, audit_version, created_at=None) -> int:
- decision in ("approve","reject") else ValueError.
- risk_score int in [0,100] (bool invalid) else ValueError.
- audit_version non-negative int (bool invalid) else ValueError.
- rule_id must be str or None else ValueError.
- SELECT user_id FROM transactions WHERE txn_id=?; missing -> ValueError; mismatch -> ValueError.
- created_at default current UTC formatted "%Y-%m-%dT%H:%M:%SZ".
- INSERT into audit_logs (txn_id,user_id,rule_id,risk_score,decision,audit_version,created_at); UPDATE transactions SET audit_version=? WHERE txn_id=?; return lastrowid (int).

7) default_audit_version(conn) -> int: SELECT COALESCE(MAX(version), 0) FROM rules WHERE active = 1; return int.

8) process_transaction(conn, txn: dict, max_concurrent: int = 3, audit_version: int | None = None, window_hours: int = 24) -> dict:
- If audit_version is None: audit_version = default_audit_version(conn).
- admitted = check_concurrency_limit(conn, txn.get("user_id"), max_concurrent, txn=txn); if not admitted raise ConcurrencyLimitError.
- result = aggregate_risk(conn, txn, rules=None, window_hours=window_hours).
- status = "approved" if decision == "approve" else "rejected"; UPDATE transactions SET status=? WHERE txn_id=?.
- rule_id = ",".join(result["matched_rules"]) if matched_rules else None.
- audit_id = write_audit(conn, txn_id, user_id, rule_id, risk_score=total_score, decision, audit_version, created_at=txn["created_at"]).
- Return dict: txn_id, status, decision, base_score, feature_score, total_score, matched_rules, features, audit_id, audit_version.
```
