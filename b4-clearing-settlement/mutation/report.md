# 变异测试报告（支付清结算 · 判分测试有效性验证）

- 生成时间（UTC）：`2026-12-26T13:43:01Z`
- 执行命令：`python mutation/run_mutation.py`
- 运行环境：Python 3.12.3 / pytest 9.2.0 / Linux-6.8.0-124-generic-aarch64-with-glibc2.39
- 变异目标：`solution/src/` 的 4 个核心模块（clearing_service.py, settlement_service.py, recon_service.py, txn_lock.py）
- 变异操作：比较运算互换/边界调整、算术 `+`/`-` 互换、布尔 `and`/`or` 互换、`True`/`False` 互换、状态与告警枚举字符串替换
- 变异体总数：**24**；杀死：**22**；存活：**2**；杀死率：**91.67%**
- 阈值：不低于 80%；结论：**PASS**

## 判定口径

每个变异体复制 `solution/src/` 到临时目录并在单点施加一处变异，以 `SUBMISSION_SRC=<临时目录>` 运行 `pytest grading/grading_tests.py -q -x`；判分返回非 0（失败/报错）或超时即记为 killed，判分通过记为 survived。

## 逐变异体结果

| ID | 文件:行 | 变异 | 结果 | 杀死用例 |
|---|---|---|---|---|
| M001 | `clearing_service.py:24` | `or` → `and` | killed | `test_clearing_creates_records_and_marks_orders_cleared` |
| M002 | `clearing_service.py:26` | `<=` → `<` | killed | `test_clearing_is_idempotent_and_respects_batch_limit` |
| M003 | `clearing_service.py:33` | `"""...` → `"""...` | killed | `test_clearing_creates_records_and_marks_orders_cleared` |
| M004 | `clearing_service.py:65` | `True` → `False` | killed | `test_clearing_creates_records_and_marks_orders_cleared` |
| M005 | `clearing_service.py:73` | `"""...` → `"""...` | killed | `test_clearing_creates_records_and_marks_orders_cleared` |
| M006 | `settlement_service.py:29` | `or` → `and` | killed | `test_duplicate_settlement_request_rejected` |
| M007 | `settlement_service.py:29` | `<=` → `<` | killed | `test_duplicate_settlement_request_rejected` |
| M008 | `settlement_service.py:31` | `or` → `and` | killed | `test_duplicate_settlement_request_rejected` |
| M009 | `settlement_service.py:33` | `or` → `and` | killed | `test_concurrent_settlement_single_winner` |
| M010 | `settlement_service.py:54` | `!=` → `==` | killed | `test_settlement_credits_balance_and_marks_clearing_settled` |
| M011 | `settlement_service.py:54` | `"pending"` → `"settled"` | killed | `test_settlement_credits_balance_and_marks_clearing_settled` |
| M012 | `settlement_service.py:87` | `"UPDATE clearing_records SET status = 'settled' WHERE c...` → `"UPDATE clearing_records SET status = 'pending' WHERE c...` | killed | `test_settlement_credits_balance_and_marks_clearing_settled` |
| M013 | `recon_service.py:25` | `or` → `and` | survived | - |
| M014 | `recon_service.py:39` | `SELECT c.clearing_id, c.account_id, c.amount_cents...` → `SELECT c.clearing_id, c.account_id, c.amount_cents...` | killed | `test_reconciliation_reports_all_difference_kinds` |
| M015 | `recon_service.py:52` | `"missing_settlement"` → `"amount_mismatch"` | killed | `test_reconciliation_reports_all_difference_kinds` |
| M016 | `recon_service.py:80` | `"amount_mismatch"` → `"missing_settlement"` | killed | `test_reconciliation_reports_all_difference_kinds` |
| M017 | `recon_service.py:97` | `SELECT s.clearing_id, s.account_id, s.amount_cents...` → `SELECT s.clearing_id, s.account_id, s.amount_cents...` | killed | `test_reconciliation_reports_all_difference_kinds` |
| M018 | `recon_service.py:110` | `"orphan_settlement"` → `"missing_settlement"` | killed | `test_reconciliation_reports_all_difference_kinds` |
| M019 | `recon_service.py:140` | `"balance_mismatch"` → `"amount_mismatch"` | killed | `test_reconciliation_reports_all_difference_kinds` |
| M020 | `txn_lock.py:31` | `or` → `and` | killed | `test_duplicate_settlement_request_rejected` |
| M021 | `txn_lock.py:33` | `False` → `True` | survived | - |
| M022 | `txn_lock.py:61` | `!=` → `==` | killed | `test_clearing_creates_records_and_marks_orders_cleared` |
| M023 | `txn_lock.py:63` | `-` → `+` | killed | `test_duplicate_settlement_request_rejected` |
| M024 | `txn_lock.py:73` | `or` → `and` | killed | `test_concurrent_settlement_single_winner` |

## 残留变异体说明

| ID | 文件:行 | 变异 | 残留原因分类 | 说明 |
|---|---|---|---|---|
| M013 | `recon_service.py:25` | `or` → `and` | 等效变异 | 等效变异（判分环境）：settings 为 None 时下游 run_in_transaction 会再次 load_settings()；settings 非 None 时判分环境变量与传入 Settings 同源，重新加载得到相同连接串与参数，行为不可区分 |
| M021 | `txn_lock.py:33` | `False` → `True` | 等效变异 | 等效变异：psycopg2 的 with conn 上下文在 autocommit=True 时仍会开启事务块（实测 with 块内 SHOW lock_timeout 保持 SET LOCAL 值、status=INTRANS），提交/回滚边界与 autocommit=False 相同 |
