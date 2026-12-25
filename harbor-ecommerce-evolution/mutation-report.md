# 变异测试报告（mutation-report.md）

- 生成时间（UTC）：`2026-12-25T14:47:12.016470+00:00`
- 变异工具：`mutation/run_mutations.py (AST operator injection; mutmut-compatible operators)`
- 执行范围：`tests/test_config.py`, `tests/test_inventory.py`, `tests/test_ledger.py`, `tests/test_migration.py`, `tests/test_txn.py`
- 基线（未变异参考解）：`16 passed in 2.31s`，passed=True，耗时 2517.7 ms
- 变异体总数：**31**
- 被杀死（killed）：**31**
- 存活（survived）：**0**
- **缺陷检出率（mutation score）：100.00%**（门槛：≥ 80%）

## 按变异算子统计

| 变异算子 | 总数 | killed | survived | 检出率 |
|---|---:|---:|---:|---:|
| arithmetic | 5 | 5 | 0 | 100.00% |
| boundary | 5 | 5 | 0 | 100.00% |
| condition_inversion | 21 | 21 | 0 | 100.00% |

## 逐变异体明细

| ID | 算子 | 文件:行 | 变异（原表达式 ==> 变异表达式） | 状态 | 耗时(ms) | 测试摘要 |
|---|---|---|---|---|---:|---|
| M001 | condition_inversion | `solution/app.py:25` | `Or->And: config or Config.from_env()  ==>  config and Config.from_env()` | killed | 456.0 | `1 failed, 3 passed in 0.25s` |
| M002 | boundary | `solution/app.py:26` | `LtE->Lt: quantity <= 0  ==>  quantity < 0` | killed | 1984.7 | `1 failed, 14 passed in 1.78s` |
| M003 | condition_inversion | `solution/app.py:33` | `Is->IsNot: price_row is None  ==>  price_row is not None` | killed | 480.8 | `1 failed, 3 passed in 0.27s` |
| M004 | arithmetic | `solution/app.py:36` | `Mult->Add: unit_price_cents * quantity  ==>  unit_price_cents + quantity` | killed | 1768.3 | `1 failed, 13 passed in 1.56s` |
| M005 | condition_inversion | `solution/app.py:39` | `Is->IsNot: order_id is None  ==>  order_id is not None` | killed | 467.4 | `1 failed, 3 passed in 0.26s` |
| M006 | condition_inversion | `solution/config.py:18` | `Or->And: raw is None or raw.strip() == ''  ==>  raw is None and raw.strip() == ''` | killed | 351.5 | `1 failed, 1 passed in 0.15s` |
| M007 | condition_inversion | `solution/config.py:18` | `Is->IsNot: raw is None  ==>  raw is not None` | killed | 326.8 | `1 failed in 0.12s` |
| M008 | condition_inversion | `solution/config.py:18` | `Eq->NotEq: raw.strip() == ''  ==>  raw.strip() != ''` | killed | 328.8 | `1 failed in 0.12s` |
| M009 | condition_inversion | `solution/config.py:25` | `Or->And: raw is None or raw.strip() == ''  ==>  raw is None and raw.strip() == ''` | killed | 352.2 | `1 failed, 1 passed in 0.15s` |
| M010 | condition_inversion | `solution/config.py:25` | `Is->IsNot: raw is None  ==>  raw is not None` | killed | 343.6 | `1 failed in 0.13s` |
| M011 | condition_inversion | `solution/config.py:25` | `Eq->NotEq: raw.strip() == ''  ==>  raw.strip() != ''` | killed | 338.0 | `1 failed in 0.13s` |
| M012 | boundary | `solution/config.py:63` | `Lt->LtE: len(ordered) < self.p95_sample_size  ==>  len(ordered) <= self.p95_sample_size` | killed | 359.8 | `1 failed, 1 passed in 0.15s` |
| M013 | arithmetic | `solution/config.py:67` | `Sub->Add: self.p95_rank - 1  ==>  self.p95_rank + 1` | killed | 360.8 | `1 failed, 1 passed in 0.15s` |
| M014 | condition_inversion | `solution/db.py:18` | `Or->And: config or Config.from_env()  ==>  config and Config.from_env()` | killed | 456.1 | `1 failed, 3 passed in 0.25s` |
| M015 | condition_inversion | `solution/db.py:19` | `Or->And: dsn or cfg.database_url  ==>  dsn and cfg.database_url` | killed | 454.5 | `1 failed, 3 passed in 0.25s` |
| M016 | condition_inversion | `solution/db.py:35` | `Or->And: config or Config.from_env()  ==>  config and Config.from_env()` | killed | 455.8 | `1 failed, 3 passed in 0.25s` |
| M017 | boundary | `solution/db.py:49` | `GtE->Gt: attempt >= cfg.max_retries  ==>  attempt > cfg.max_retries` | killed | 339.6 | `1 failed in 0.14s` |
| M018 | arithmetic | `solution/db.py:52` | `Mult->Add: cfg.retry_backoff_seconds * attempt  ==>  cfg.retry_backoff_seconds + attempt` | killed | 4582.9 | `1 failed, 4 passed in 4.37s` |
| M019 | condition_inversion | `solution/db.py:54` | `IsNot->Is: conn is not None  ==>  conn is None` | killed | 587.4 | `1 failed, 4 passed in 0.38s` |
| M020 | boundary | `solution/inventory.py:28` | `LtE->Lt: quantity <= 0  ==>  quantity < 0` | killed | 797.2 | `1 failed, 6 passed in 0.59s` |
| M021 | condition_inversion | `solution/inventory.py:36` | `Is->IsNot: row is None  ==>  row is not None` | killed | 464.7 | `1 failed, 3 passed in 0.26s` |
| M022 | boundary | `solution/inventory.py:39` | `Lt->LtE: on_hand < quantity  ==>  on_hand <= quantity` | killed | 704.5 | `1 failed, 5 passed in 0.49s` |
| M023 | arithmetic | `solution/inventory.py:41` | `Sub->Add: on_hand - quantity  ==>  on_hand + quantity` | killed | 480.7 | `1 failed, 3 passed in 0.26s` |
| M024 | condition_inversion | `solution/inventory.py:51` | `Or->And: config or Config.from_env()  ==>  config and Config.from_env()` | killed | 465.3 | `1 failed, 3 passed in 0.26s` |
| M025 | condition_inversion | `solution/ledger.py:28` | `Is->IsNot: row is None  ==>  row is not None` | killed | 478.8 | `1 failed, 3 passed in 0.27s` |
| M026 | condition_inversion | `solution/ledger.py:37` | `Eq->NotEq: current_seq == 0  ==>  current_seq != 0` | killed | 479.8 | `1 failed, 3 passed in 0.27s` |
| M027 | condition_inversion | `solution/ledger.py:38` | `IsNot->Is: last is not None  ==>  last is None` | killed | 471.8 | `1 failed, 3 passed in 0.27s` |
| M028 | condition_inversion | `solution/ledger.py:42` | `Or->And: last is None or int(last[1]) != current_seq  ==>  last is None and int(last[1]) != current_seq` | killed | 1383.0 | `1 failed, 10 passed in 1.18s` |
| M029 | condition_inversion | `solution/ledger.py:42` | `Is->IsNot: last is None  ==>  last is not None` | killed | 1099.2 | `1 failed, 8 passed in 0.89s` |
| M030 | condition_inversion | `solution/ledger.py:42` | `NotEq->Eq: int(last[1]) != current_seq  ==>  int(last[1]) == current_seq` | killed | 1134.8 | `1 failed, 8 passed in 0.92s` |
| M031 | arithmetic | `solution/ledger.py:48` | `Add->Sub: current_seq + 1  ==>  current_seq - 1` | killed | 484.0 | `1 failed, 3 passed in 0.27s` |

## 复跑命令

```bash
cd harbor-ecommerce-evolution
python -m mutation.run_mutations
```

机器可读结果：`mutation-results.json`（逐变异体含 `status` / `operator` / `detail`）。
