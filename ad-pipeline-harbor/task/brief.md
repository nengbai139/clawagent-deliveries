# Harbor 任务说明 · 广告投放 · 数据管道重构（困难）

## 1. 背景

某虚构广告投放平台有一个遗留 SQLite 数据管道：广告主（`advertisers`）、投放计划（`campaigns`）、
曝光明细（`impressions`）三张源表需要先由迁移脚本建好并灌入种子数据，再由管道脚本按计划聚合投放指标
（曝光、点击、转化、花费、CTR、CPA），把每次运行的汇总写入 `pipeline_runs`、把跳过的脏数据写入
`pipeline_logs`。现有实现散落在临时脚本里，缺少 `up/down` 迁移、缺少可复现的判分测试与配置载体。

**数据声明**：本任务全部广告主、计划、曝光记录均为虚构测试数据，由
`environment/generate_seed.py` 以固定随机种子 `20261226` 生成；不含任何真实生产数据、个人信息或有效凭证。

## 2. 任务范围

你需要从空提交开始，在 `solution/` 下实现两个模块（只使用 Python 标准库 `sqlite3` + `numpy`）：

1. `solution/migrate.py`：迁移脚本，支持 `up(db_path, seed=None, seed_path=None)` 与 `down(db_path)`；
2. `solution/pipeline.py`：聚合管道，支持 `run_pipeline(db_path, rounds=None, now=None, clock=None)`。

环境由 `environment/setup.sh` 稳定复现：重新生成 `data/seed_data.json`（与仓库内
`environment/seed_data.json` 逐字节一致）并创建空的 `data/ad_pipeline.db`。

## 3. 迁移脚本契约（`solution/migrate.py`）

### 3.1 导出符号

- `SCHEMA_VERSION = "0001_ad_pipeline"`
- `class MigrationError(RuntimeError)`
- `up(db_path, seed=None, seed_path=None) -> dict`
- `down(db_path) -> dict`
- CLI：`python3 solution/migrate.py up --db PATH [--seed PATH]` / `down --db PATH`，标准输出打印一行 JSON。

### 3.2 种子数据

种子 JSON 结构：`meta`、`advertisers[]`、`campaigns[]`、`impressions[]`。字段：

- `advertisers`: `advertiser_id`（唯一）、`name`、`created_at`
- `campaigns`: `campaign_id`（唯一）、`advertiser_id`（须存在于 advertisers）、`name`、`channel`、`status`、`daily_budget_cents`（非负整数）
- `impressions`: `impression_id`（唯一）、`campaign_id`（须存在于 campaigns）、`event_time`、`cost_cents`/`clicks`/`conversions`（非负整数）

默认种子路径优先级：显式 `seed_path` > 环境变量 `AD_PIPELINE_SEED_PATH` >
`<包根>/environment/seed_data.json`。

### 3.3 表结构

`up` 必须在**空库**上建出以下 6 张表与 3 个索引：

- `advertisers(advertiser_id TEXT PK, name, created_at)`
- `campaigns(campaign_id TEXT PK, advertiser_id FK→advertisers, name, channel, status, daily_budget_cents CHECK >=0)`
- `impressions(row_id INTEGER PK AUTOINCREMENT, impression_id TEXT, campaign_id FK→campaigns, event_time, cost_cents, clicks, conversions)`
  - 索引 `idx_impressions_campaign_time(campaign_id, event_time)`
  - 索引 `idx_impressions_impression_id(impression_id)`
- `pipeline_runs(run_id INTEGER PK AUTOINCREMENT, started_at, finished_at, rounds, campaign_count,
  total_impressions, total_clicks, total_conversions, total_cost_cents, p95_latency_ms,
  skipped_duplicates, skipped_missing_fk)`
- `pipeline_logs(log_id INTEGER PK AUTOINCREMENT, run_id FK→pipeline_runs, level, message, created_at)`
  - 索引 `idx_pipeline_logs_run_id(run_id)`
- `schema_migrations(version TEXT PK, applied_at)`，`up` 后包含一行 `SCHEMA_VERSION`。

### 3.4 行为要求

- `up` 先校验种子数据：重复主键、缺失外键、负数指标均抛 `MigrationError`（例如消息含
  `duplicate impression_id`、`missing campaign_id`、`missing advertiser_id`），且不留下半截 schema。
- `up` 对已存在 schema 的库抛 `MigrationError`（消息含 `already present`），不得改动已有数据。
- 成功后返回 JSON 可序列化 dict，至少包含 `status="up"`、`schema_version`、
  `row_counts={"advertisers": n, "campaigns": n, "impressions": n}`、`indexes`。
- `down` 按依赖逆序删表：`pipeline_logs → pipeline_runs → impressions → campaigns → advertisers → schema_migrations`，
  可重复执行；返回 `status="down"`、`dropped_tables`、`remaining_tables=[]`。

## 4. 聚合管道契约（`solution/pipeline.py`）

### 4.1 导出符号

- `DEFAULT_ROUNDS = 5`
- `ROUNDS_ENV = "AD_PIPELINE_ROUNDS"`
- `class PipelineError(RuntimeError)`
- `compute_p95(latencies_ms: list[float]) -> float`：空列表返回 `0.0`，否则用
  `numpy.percentile(..., 95)` 计算 P95。
- `aggregate_campaign_metrics(conn) -> (metrics, diagnostics)`：单轮聚合，不写库。
- `run_pipeline(db_path, rounds=None, now=None, clock=None) -> dict`
- CLI：`python3 solution/pipeline.py run --db PATH [--rounds N]`，标准输出打印一行 JSON。

### 4.2 单轮聚合口径

- 重复 `impression_id`：只保留 `row_id` 最小的一条，其余跳过；`duplicate_impression_ids` 按升序列出被重复的 id。
- `campaign_id` 不存在的孤儿曝光：跳过；`missing_campaign_ids` 按升序列出缺失的 campaign_id。
- 指标按 `campaign_id` 升序输出，只包含至少有一条有效曝光的计划；字段：
  `campaign_id`、`advertiser_id`、`channel`、`status`、`impressions`、`clicks`、`conversions`、`cost_cents`、
  `ctr`（`round(clicks / impressions, 6)`）、`cpa_cents`（`conversions > 0` 时 `round(cost_cents / conversions, 2)`，否则 `None`）。
- `diagnostics` 至少包含：`total_rows`、`used_rows`、`skipped_rows`、`duplicate_impression_ids`、
  `missing_campaign_ids`、`skipped_duplicates`、`skipped_missing_fk_rows`。
- 空表（0 行）必须返回 `metrics=[]`、`skipped_rows=0`，不得抛异常。
- 缺少 `campaigns` 或 `impressions` 表时抛 `PipelineError`。

### 4.3 多轮与落库

- 默认执行 **5 轮**聚合，逐计划对数值指标取中位数（`statistics.median`）；轮数可由
  `run_pipeline(..., rounds=N)` 或环境变量 `AD_PIPELINE_ROUNDS` 覆盖（显式参数优先）。
  非法轮数（非正整数、布尔值、非整数）抛 `ValueError`；`AD_PIPELINE_ROUNDS` 非整数或 `< 1` 也抛 `ValueError`。
- 每轮用 `clock()`（默认 `time.perf_counter`）测量毫秒延迟，负值钳制为 `0.0`；
  `p95_latency_ms = compute_p95(latencies_ms)`。
- 数据库文件不存在抛 `FileNotFoundError`（消息含 `database not found`）。
- 将汇总写入 `pipeline_runs`，将诊断日志写入 `pipeline_logs`（事务内）：
  - 每个重复 id 一条 `WARNING`，消息 `skipped duplicate impression_id=<id>`；
  - 每个缺失 campaign id 一条 `WARNING`，消息 `skipped impressions with missing campaign_id=<id>`；
  - 一条 `INFO`，消息 `pipeline completed rounds=<rounds> campaigns=<len(metrics)> impressions=<total_impressions>`。
- 重复运行应幂等：指标不变，`pipeline_runs` / `pipeline_logs` 追加新记录。
- 返回 dict 至少包含：`run_id`、`rounds`、`started_at`、`finished_at`、`metrics`、
  `p95_latency_ms`、`latencies_ms`、`diagnostics`、`logs_written`；`now` 可传入 ISO 字符串或 datetime 以便测试确定性。

## 5. 配置载体与回滚

| 参数 | 载体 | 默认值 | 生效方式 | 回滚值 |
|---|---|---|---|---|
| 聚合轮数 | 环境变量 `AD_PIPELINE_ROUNDS`（或 `run_pipeline(rounds=...)`） | `5` | 每次进程启动时读取；无需重启服务 | 删除变量或设为 `5` |
| 种子路径 | 环境变量 `AD_PIPELINE_SEED_PATH`（或 `up(seed_path=...)`） | `environment/seed_data.json` | 每次 `migrate.py up` 时读取 | 删除变量 |
| 环境数据目录 | `AD_PIPELINE_DATA_DIR`（`environment/setup.sh`） | `data/` | 运行 `setup.sh` 时读取 | 删除变量 |
| 判分提交目录 | `scoring/judge.py --solution` | `solution/` | 每次调用时生效 | `--solution solution/` |

## 6. 判分与验收

- 判分命令：`python3 scoring/judge.py --solution solution/` 输出 `YES`（退出码 0）；
  `python3 scoring/judge.py --solution empty/` 输出 `NO`（退出码 1）。
- 全量测试：`pytest tests/ -v`（在 `ad-pipeline-harbor/` 目录下执行）。
- 变异测试：`tests/mutation_report.md` 至少 10 个变异点、杀死率 ≥ 80%。
- 里程碑、依赖图、各里程碑检查点在 `task/milestones.md` 与 `task/dependency-graph.md`。
- 模型试做与反作弊审计在 `audit/model_trial.md`、`audit/anti_cheat.md`。
- 来源与授权在 `licenses/SOURCES.md`。

## 7. 不做的事

不接真实广告平台 API、不处理真实生产数据、不做前端界面、不做分布式部署、不引入外部数据库或缓存服务。
