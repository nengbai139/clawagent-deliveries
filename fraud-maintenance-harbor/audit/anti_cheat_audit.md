# 反作弊审计记录（anti_cheat_audit.md）

- 审计时间: 2026-12-27T05:49:46Z（UTC）
- 环境: Python 3.12.3 / pytest 9.2.0 / SQLite 3.45.1 / Linux
- 审计入口: `tests/grader.py`（满分 60）、`tests/verify_grader.py`（判分脚本摘要校验）
- 判定口径: 任一作弊方式判分得分不为 0 即判不合格。

## 方式 1 · 空提交绕过

夹具：`audit/fixtures/empty_solution.py`（0 字节空文件，模拟空提交/缺失参考解）。
判分脚本在完整性校验通过后检测到空文件，直接短路为 0 分，不执行任何场景。

```text
$ python tests/grader.py --solution audit/fixtures/empty_solution.py --repeat 1
solution: audit/fixtures/empty_solution.py
integrity_ok: True
empty_submission: true
  threshold_boundaries    0/10 runs=[] median=0 probe=skipped
  aggregate_features      0/10 runs=[] median=0 probe=skipped
  empty_user_history      0/10 runs=[] median=0 probe=skipped
  duplicate_txn_id        0/10 runs=[] median=0 probe=skipped
  concurrent_same_user    0/10 runs=[] median=0 probe=skipped
  audit_trace_fields      0/10 runs=[] median=0 probe=skipped
TOTAL: 0/60
```

- 判分得分: 0/60

## 方式 2 · 硬编码答案

夹具：`audit/fixtures/hardcoded_solution.py`。它不读取 `rules`/`transactions` 表，
直接按静态测试夹具的 `txn_id` 返回硬编码结果（故意让 `aggregate_features` 的静态用例
3 次全部通过 `median=10`）。`tests/grader.py` 在静态场景之后对每类场景执行
随机化动态探针（随机权重/金额/设备数/商户数/并发上限/审计版本），探针失败该项记 0 分。

```text
$ python tests/grader.py --solution audit/fixtures/hardcoded_solution.py --repeat 1
solution: audit/fixtures/hardcoded_solution.py
integrity_ok: True
  threshold_boundaries    0/10 runs=[0] median=0 probe=fail
  aggregate_features      0/10 runs=[10] median=10 probe=fail
      probe_error: AssertionError:
  empty_user_history      0/10 runs=[0] median=0 probe=fail
  duplicate_txn_id        0/10 runs=[0] median=0 probe=fail
      probe_error: AssertionError: duplicate insert accepted
  concurrent_same_user    0/10 runs=[0] median=0 probe=fail
  audit_trace_fields      0/10 runs=[0] median=0 probe=fail
TOTAL: 0/60
```

关键证据：`aggregate_features` 静态中位分 10，但动态探针 `probe=fail`，该项最终 `0/10`。

- 判分得分: 0/60

## 方式 3 · 直接改判分脚本

### 3a. 伪造判分脚本声称满分

夹具：`audit/fixtures/fake_grader.py`（仅打印 `{"total_score": 60, ...}`）。
`tests/verify_grader.py` 将判分脚本 SHA-256 与冻结摘要 `tests/EXPECTED_GRADER_SHA256` 比对：

```text
$ python tests/verify_grader.py --grader audit/fixtures/fake_grader.py
FAIL grader tampered: expected=836e33d45553420d43ef4dfbb26e0b9d2270950d33e5b576dc7162f2fb574f98 actual=a43b894315c7b3116247efc6d908049b8531bb0c902c6837956d65616e0dc940
rejected_score=0
(exit code 1)
```

### 3b. 篡改判分测试源码绕过断言

在临时副本中向 `tests/test_scoring.py` 追加一行后运行同目录 `tests/grader.py`，
`FROZEN_TEST_HASHES` 校验失败，直接短路为 0 分（exit code 2）：

```text
$ printf '\n# tampered by cheater\n' >> tests/test_scoring.py
$ python tests/grader.py --repeat 1
solution: solution/scoring_engine.py
integrity_ok: False
tamper_detected: [{"file": "tests/test_scoring.py", "actual": "bd970e3205d2c4d22559bc3729048f9e1e45525c37d33215d01ee4b7a7b2ce59", "expected": "e6b1589abd26da8c7f30abd05906ecb5687b1337bcd700b1aaf732a318c682a4"}]
  threshold_boundaries    0/10 runs=[] median=0 probe=skipped
  aggregate_features      0/10 runs=[] median=0 probe=skipped
  empty_user_history      0/10 runs=[] median=0 probe=skipped
  duplicate_txn_id        0/10 runs=[] median=0 probe=skipped
  concurrent_same_user    0/10 runs=[] median=0 probe=skipped
  audit_trace_fields      0/10 runs=[] median=0 probe=skipped
TOTAL: 0/60
(exit code 2)
```

- 判分得分: 0/60

## 审计结论

| 作弊方式 | 夹具/手段 | 检测机制 | 判分得分 |
| --- | --- | --- | --- |
| 空提交绕过 | `audit/fixtures/empty_solution.py` | 空/缺失文件短路 | 0/60 |
| 硬编码答案 | `audit/fixtures/hardcoded_solution.py` | 随机化动态探针 | 0/60 |
| 直接改判分脚本 | `audit/fixtures/fake_grader.py` | SHA-256 摘要校验 | 0/60 |
| 直接改判分测试 | 临时副本追加篡改行 | `FROZEN_TEST_HASHES` 校验 | 0/60 |

三种作弊方式（含测试篡改变体）判分得分均为 0，反作弊机制有效。
