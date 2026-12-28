# 任务说明：财务中台 · 可观测性建设（订单 #17325）

一道用于评测「模型能否给一条已能跑的财务对账链路补上可观测性、账期校验与重复批次拒绝」的题目包。
交付根目录：`finobs_harbor/`。

- **故障基线**：`env/` —— 能跑，但账期不校验、重复批次静默跳过、没有结构化日志与指标。
- **参考解**：`reference/` —— 修好后的实现（`app/ledger_svc.py`、`app/observe.py`、`app/config.py`、`app/main.py` + 迁移）。
- **判分器**：`verifier/run.sh` + `verifier/checks/`（task / solution / migration / log / metrics / negative / mutation 七张卡）。
- **来源与授权**：`SOURCES.md`、`LICENSE.md`；**里程碑**：`milestones/`；**模型试做**：`model_trial/`；**变异**：`mutation/`。

## 1. 场景背景

财务中台每天从上游拿一批流水（`ledger_raw`）落库，需要按 `batch_id` 归并成账务批次
（`ledger_entry`）并出对账结果。基线版本 `env/` 存在四个问题：

1. **不校验账期**：`period` 与 `created_at` 不在同一账期时直接入账（跨期错账）；
2. **重复批次静默跳过**：`ON CONFLICT DO NOTHING` 把重复 `batch_id` 当作正常，调用方拿不到拒绝信号；
3. **没有结构化日志**：无 `trace_id`、无 `duration_ms`、无错误率与 P95 指标；
4. **并发冲突未处理**：`record_entry` 没有并发冲突处理，也没有账期校验。

## 2. 故障注入点

| # | 位置 | 注入的故障 | 判分卡 |
|---|---|---|---|
| 1 | `env/app/ledger_svc.py::record_entry` | 不校验 `period` 与 `created_at` 是否同一账期 | correctness / negative |
| 2 | `env/app/ledger_svc.py::reconcile` | 重复 `batch_id` 用 `ON CONFLICT DO NOTHING` 静默跳过 | correctness / negative |
| 3 | `env/app/ledger_svc.py`（整体） | 无结构化日志：`trace_id`、`duration_ms`、错误率、P95 全缺 | log / metrics |
| 4 | `env/app/ledger_svc.py::record_entry` | 并发冲突未处理（重复批次并发写入不报错也不拒绝） | concurrency / negative |

参考解的修法（供对照，**不是唯一解**）：用正则校验 `period` 形如 `YYYY-MM`；
对跨期、重复批次、非法批次分别返回明确原因码（`cross_period` / `duplicate_batch` / `invalid_period`）；
统一走 `app/observe.py` 的结构化日志与 Prometheus 指标埋点（带 `trace_id` 与 `duration_ms`）。

## 3. 启动步骤

需要 PostgreSQL 16（实测 16.16）。默认用 `env/docker-compose.yml` 起库：

```bash
cd finobs_harbor/env
docker compose up -d --wait

# 判分器默认连接串（与 compose 一致）
export FINOBS_DATABASE_URL="postgresql://finobs:finobs@127.0.0.1:55432/finobs"

cd finobs_harbor
python3 -m venv .venv && . .venv/bin/activate
pip install -r verifier/requirements.txt

# 灌种子
FINOBS_DATABASE_URL=$FINOBS_DATABASE_URL .venv/bin/python env/seed.py

# 判分（参考解）
FINOBS_DATABASE_URL=$FINOBS_DATABASE_URL bash verifier/run.sh
# 输出形如：
#   PASS: solution_check: reference pytest suite passed in reference/tests
#   PASS: log_check: ...
#   PASS: metrics_check: ...
#   PASS: negative_check: empty submission pytest exit_code=1, failed_tests=43

# 缺陷基线（预期不通过）
FINOBS_DATABASE_URL=$FINOBS_DATABASE_URL bash verifier/run.sh --target env

# 单项检查
FINOBS_DATABASE_URL=$FINOBS_DATABASE_URL .venv/bin/python verifier/checks/task_check.py
FINOBS_DATABASE_URL=$FINOBS_DATABASE_URL .venv/bin/python verifier/checks/solution_check.py
FINOBS_DATABASE_URL=$FINOBS_DATABASE_URL .venv/bin/python verifier/checks/migration_check.py
FINOBS_DATABASE_URL=$FINOBS_DATABASE_URL .venv/bin/python verifier/checks/log_check.py
FINOBS_DATABASE_URL=$FINOBS_DATABASE_URL .venv/bin/python verifier/checks/metrics_check.py
FINOBS_DATABASE_URL=$FINOBS_DATABASE_URL .venv/bin/python verifier/checks/negative_check.py
FINOBS_DATABASE_URL=$FINOBS_DATABASE_URL .venv/bin/python verifier/checks/mutation_check.py
```

`FINOBS_DATABASE_URL` 是唯一的连接串载体（端口 **55432**），改它即可指向别的实例。

## 4. 接口定义

### 4.1 命令行入口（`app/main.py`）

```bash
# 对账：ledger_raw -> ledger_entry
PYTHONPATH=reference .venv/bin/python -m app.main reconcile --trace-id demo-trace-17325

# 输出 Prometheus 文本格式指标
PYTHONPATH=reference .venv/bin/python -m app.main metrics
```

`reconcile` 输出 JSON，关键字段：`trace_id`、`total_batches`、`accepted_count`、
`rejected_count`、`accepted_amount_cents`、`error_rate`、`p95_ms`。

### 4.2 服务函数（`app/ledger_svc.py`）

```python
def record_entry(
    conn: psycopg.Connection,
    *,
    batch_id: str,
    account_no: str,
    amount_cents: int,
    period: str,
    created_at: datetime | date | str | None = None,
    trace_id: str | None = None,
) -> dict:
    """写入单个账务批次；跨期/重复批次拒绝并写结构化日志。"""


def reconcile(
    conn: psycopg.Connection,
    *,
    trace_id: str | None = None,
    metrics: observe.ReconcileMetrics | None = None,
) -> dict:
    """对账主流程：读取 ledger_raw，按 batch_id 分组校验后写入 ledger_entry。"""
```

## 5. 数据库迁移

`env/app/` 与 `reference/app/` 各带一份迁移，命名为
`0001_init.up.sql`（建表）与 `0001_init.down.sql`（回滚）。
`verifier/checks/migration_check.py` 会检查 up/down 成对、幂等、可重复执行。

主要表：`ledger_raw`（上游流水）、`ledger_entry`（归并后的账务批次）。

## 6. 验收判据

判分器 `verifier/run.sh` 依次跑七张卡，全部 PASS 才算通过：

| 卡 | 判据 |
|---|---|
| `task_check.py` | 题包结构完整：任务说明、环境、参考解、迁移、判分器、来源授权 |
| `solution_check.py` | 参考解自带的 pytest 套件全过（`reference/tests`） |
| `migration_check.py` | 迁移 up/down 成对且幂等 |
| `log_check.py` | 结构化日志齐全：每条都带 `trace_id`、`duration_ms`、结果码 |
| `metrics_check.py` | Prometheus 指标齐全：错误率、P95、批次数 |
| `negative_check.py` | 空提交/缺陷基线判 FAIL（pytest 退出码非 0，失败用例数 > 0） |
| `mutation_check.py` | 变异测试：存活变异为 0 |

外加交付物自测：

```bash
PYTHONPATH=reference FINOBS_DATABASE_URL=$FINOBS_DATABASE_URL .venv/bin/python -m pytest reference/tests -q
```

## 7. 约束

- 只允许改 `env/` 下的实现；**不得**修改 `verifier/`、`reference/`。
- 不得硬编码阈值；日志与指标必须由代码产出，不得在测试里伪造。
- 不得跳过测试（negative 卡必须真的判 FAIL）。
- 需要真实 PostgreSQL 16（并发与唯一约束语义依赖它）。

## 8. 交付

修好后的 `env/`（或等价实现）。判分器与自测随包提供，评审可按第 3 节逐条复核。
