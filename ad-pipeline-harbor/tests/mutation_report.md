# 变异测试报告

- 被测文件：`solution/pipeline.py`
- 判分测试：`tests/test_pipeline.py`
- 环境：Python 3.12.3 / pytest 8.1.0 / Linux-6.8.0-124-generic-aarch64-with-glibc2.39
- 运行命令：`python3 scoring/mutate.py --solution solution --tests tests/test_pipeline.py --report tests/mutation_report.md --json tests/mutation_results.json`
- 汇总：共 53 个变异体，杀死 53 个，存活 0 个，杀死率 **100.0%**

| 序号 | 变异算子 | 变异点 | 是否被杀 | 备注 |
|---|---|---|---|---|
| 1 | Const Int 5->4 | `solution/pipeline.py:25:17` `5` → `4` | 是 | 6 failed, 6 passed in 0.22s |
| 2 | Const Int 0->1 | `solution/pipeline.py:35:58` `0` → `1` | 是 | 1 failed, 11 passed in 0.22s |
| 3 | Compare is->is not | `solution/pipeline.py:39:7` `now is None` → `now is not None` | 是 | 2 failed, 10 passed in 0.22s |
| 4 | Const Int 0->1 | `solution/pipeline.py:44:64` `0` → `1` | 是 | 1 failed, 11 passed in 0.24s |
| 5 | BoolOp or->and | `solution/pipeline.py:50:7` `raw is None or raw.strip() == ''` → `raw is None and raw.strip() == ''` | 是 | 9 failed, 3 passed in 0.19s |
| 6 | Compare is->is not | `solution/pipeline.py:50:7` `raw is None` → `raw is not None` | 是 | 9 failed, 3 passed in 0.18s |
| 7 | Compare ==->!= | `solution/pipeline.py:50:22` `raw.strip() == ''` → `raw.strip() != ''` | 是 | 1 failed, 11 passed in 0.22s |
| 8 | Compare <-><= | `solution/pipeline.py:56:7` `value < 1` → `value <= 1` | 是 | 1 failed, 11 passed in 0.23s |
| 9 | Const Int 1->0 | `solution/pipeline.py:56:15` `1` → `0` | 是 | 1 failed, 11 passed in 0.22s |
| 10 | UnaryOp RemoveNot | `solution/pipeline.py:62:7` `not latencies_ms` → `latencies_ms` | 是 | 3 failed, 9 passed in 0.22s |
| 11 | Const Float 0.0->1.0 | `solution/pipeline.py:63:15` `0.0` → `1.0` | 是 | 1 failed, 11 passed in 0.23s |
| 12 | Const Int 95->94 | `solution/pipeline.py:64:70` `95` → `94` | 是 | 3 failed, 9 passed in 0.22s |
| 13 | UnaryOp RemoveNot | `solution/pipeline.py:69:7` `not path.is_file()` → `path.is_file()` | 是 | 11 failed, 1 passed in 0.16s |
| 14 | Compare is not->is | `solution/pipeline.py:80:11` `row is not None` → `row is None` | 是 | 11 failed, 1 passed in 0.16s |
| 15 | UnaryOp RemoveNot | `solution/pipeline.py:88:11` `not _table_exists(conn, required)` → `_table_exists(conn, required)` | 是 | 11 failed, 1 passed in 0.16s |
| 16 | Const Int 0->1 | `solution/pipeline.py:91:77` `0` → `1` | 是 | 11 failed, 1 passed in 0.16s |
| 17 | Const Int 0->1 | `solution/pipeline.py:94:17` `0` → `1` | 是 | 11 failed, 1 passed in 0.17s |
| 18 | Const Int 0->1 | `solution/pipeline.py:96:12` `0` → `1` | 是 | 1 failed, 11 passed in 0.23s |
| 19 | Const Int 0->1 | `solution/pipeline.py:103:12` `0` → `1` | 是 | 1 failed, 11 passed in 0.23s |
| 20 | BinOp -->+ | `solution/pipeline.py:110:27` `total_rows - distinct_ids` → `total_rows + distinct_ids` | 是 | 3 failed, 9 passed in 0.23s |
| 21 | Const Int 0->1 | `solution/pipeline.py:115:17` `0` → `1` | 是 | 11 failed, 1 passed in 0.16s |
| 22 | Const Int 0->1 | `solution/pipeline.py:137:16` `0` → `1` | 是 | 4 failed, 8 passed in 0.23s |
| 23 | BinOp /->* | `solution/pipeline.py:144:20` `clicks / impressions` → `clicks * impressions` | 是 | 5 failed, 7 passed in 0.24s |
| 24 | Const Int 6->5 | `solution/pipeline.py:144:42` `6` → `5` | 是 | 1 failed, 11 passed in 0.23s |
| 25 | BinOp /->* | `solution/pipeline.py:145:26` `cost_cents / conversions` → `cost_cents * conversions` | 是 | 4 failed, 8 passed in 0.23s |
| 26 | Const Int 2->1 | `solution/pipeline.py:145:52` `2` → `1` | 是 | 4 failed, 8 passed in 0.23s |
| 27 | Compare >->>= | `solution/pipeline.py:145:58` `conversions > 0` → `conversions >= 0` | 是 | 10 failed, 2 passed in 0.17s |
| 28 | Const Int 0->1 | `solution/pipeline.py:145:72` `0` → `1` | 是 | 1 failed, 11 passed in 0.23s |
| 29 | BinOp -->+ | `solution/pipeline.py:164:28` `total_rows - used_rows` → `total_rows + used_rows` | 是 | 3 failed, 9 passed in 0.23s |
| 30 | Compare is not->is | `solution/pipeline.py:174:37` `v is not None` → `v is None` | 是 | 10 failed, 2 passed in 0.18s |
| 31 | UnaryOp RemoveNot | `solution/pipeline.py:175:7` `not non_null` → `non_null` | 是 | 10 failed, 2 passed in 0.19s |
| 32 | Const Int 0->1 | `solution/pipeline.py:190:36` `0` → `1` | 是 | 2 failed, 10 passed in 0.23s |
| 33 | Const Int 0->1 | `solution/pipeline.py:191:30` `0` → `1` | 是 | 2 failed, 10 passed in 0.22s |
| 34 | Const Int 0->1 | `solution/pipeline.py:192:29` `0` → `1` | 是 | 2 failed, 10 passed in 0.22s |
| 35 | Compare is->is not | `solution/pipeline.py:207:7` `rounds is None` → `rounds is not None` | 是 | 10 failed, 2 passed in 0.16s |
| 36 | BoolOp or->and | `solution/pipeline.py:209:7` `isinstance(rounds, bool) or not isinstance(rounds, int) or rounds < 1` → `isinstance(rounds, bool) and (not isinstance(rounds, int)) and (rounds < 1)` | 是 | 1 failed, 11 passed in 0.23s |
| 37 | UnaryOp RemoveNot | `solution/pipeline.py:209:35` `not isinstance(rounds, int)` → `isinstance(rounds, int)` | 是 | 11 failed, 1 passed in 0.16s |
| 38 | Compare <-><= | `solution/pipeline.py:209:66` `rounds < 1` → `rounds <= 1` | 是 | 2 failed, 10 passed in 0.22s |
| 39 | Const Int 1->0 | `solution/pipeline.py:209:75` `1` → `0` | 是 | 1 failed, 11 passed in 0.23s |
| 40 | Compare is not->is | `solution/pipeline.py:211:20` `clock is not None` → `clock is None` | 是 | 11 failed, 1 passed in 0.17s |
| 41 | BinOp *->/ | `solution/pipeline.py:222:25` `(tick() - t0) * 1000.0` → `(tick() - t0) / 1000.0` | 是 | 1 failed, 11 passed in 0.23s |
| 42 | BinOp -->+ | `solution/pipeline.py:222:26` `tick() - t0` → `tick() + t0` | 是 | 1 failed, 11 passed in 0.23s |
| 43 | Const Float 1000.0->999.0 | `solution/pipeline.py:222:41` `1000.0` → `999.0` | 是 | 1 failed, 11 passed in 0.23s |
| 44 | Const Float 0.0->1.0 | `solution/pipeline.py:223:55` `0.0` → `1.0` | 是 | 1 failed, 11 passed in 0.24s |
| 45 | Compare is->is not | `solution/pipeline.py:225:15` `first_diagnostics is None` → `first_diagnostics is not None` | 是 | 11 failed, 1 passed in 0.17s |
| 46 | Compare is->is not | `solution/pipeline.py:230:11` `first_diagnostics is None` → `first_diagnostics is not None` | 是 | 11 failed, 1 passed in 0.18s |
| 47 | Const Bool True->False | `solution/pipeline.py:298:57` `True` → `False` | 是 | 1 failed, 11 passed in 0.23s |
| 48 | Const Bool True->False | `solution/pipeline.py:300:45` `True` → `False` | 是 | 1 failed, 11 passed in 0.26s |
| 49 | Const Bool False->True | `solution/pipeline.py:307:78` `False` → `True` | 是 | 1 failed, 11 passed in 0.25s |
| 50 | Const Int 2->1 | `solution/pipeline.py:308:15` `2` → `1` | 是 | 1 failed, 11 passed in 0.24s |
| 51 | Const Bool True->False | `solution/pipeline.py:309:39` `True` → `False` | 是 | 1 failed, 11 passed in 0.25s |
| 52 | Const Int 0->1 | `solution/pipeline.py:310:11` `0` → `1` | 是 | 1 failed, 11 passed in 0.25s |
| 53 | Compare ==->!= | `solution/pipeline.py:313:3` `__name__ == '__main__'` → `__name__ != '__main__'` | 是 | 12 errors in 0.15s |
