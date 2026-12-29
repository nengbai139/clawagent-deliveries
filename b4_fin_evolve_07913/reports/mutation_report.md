# 变异测试报告（订单 16926）

- 生成时间：`2026-12-29T02:15:03Z`
- 变异目标：`reference_solution/src/ledger_service.py` (sha256 `808499e4648c8990…`)
- 变异体总数：**6**；杀死：**6**；存活：**0**
- 杀死率：**100.00%**（阈值 >= 80%）
- 结论：**PASS**

| 变异体 | 算子 | 说明 | 结果 | pytest exit_code |
| --- | --- | --- | --- | --- |
| M01 | 删行 (delete-line) | 删除 balance_service.apply_delta 调用（跨模块余额更新丢失） | KILLED | 1 |
| M02 | 删行 (delete-line) | 删除 journal_service.post_journal_lines 调用（明细分录丢失） | KILLED | 1 |
| M03 | 改布尔 (boolean) | debit/credit 方向判断取反（余额符号反转） | KILLED | 1 |
| M04 | 改布尔 (boolean) | 唯一约束判断取反（PostingConflict 不再抛出） | KILLED | 1 |
| M05 | 改算术 (arithmetic) | credit 方向符号取反（else -amount_cents -> else amount_cents） | KILLED | 1 |
| M06 | 删索引 (index) | 删除行元组下标 row[0]（int(row) 类型错误） | KILLED | 1 |
