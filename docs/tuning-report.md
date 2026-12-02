# 数据库连接池与参数调优记录（订单 #2982 · 【S4-PERF-010】）

> 本文件是订单 #2982 的**调优记录**：参数调整值与依据、连接预算、150 并发下的
> 前后对比数据、风险与回滚方式。
> 交付说明（怎么跑、怎么验）见 [docs/orders/2982.md](orders/2982.md)。

---

## 1. 环境与假设

### 1.1 实测环境

| 项 | 值 |
|---|---|
| 平台 | Linux 6.8.0-124-generic（aarch64），4 vCPU，MemTotal 7.5 GiB |
| Python | 3.12.3（仓库内 `.venv`） |
| 数据库 | PostgreSQL 16.15（Ubuntu 16.15-0ubuntu0.24.04.1），本地实例 |
| ORM / 框架 | SQLAlchemy 2.1.9 / FastAPI 0.165.0 / uvicorn 0.55.0 |
| 驱动 / 压测客户端 | psycopg 3.3.9 / aiohttp 3.14.5 |
| 测试框架 | pytest 9.2.0 |

**后端版本（服务端版本行 ⇒ 证据里的后端确实是 PostgreSQL 16）**：

```
$ psql -h 127.0.0.1 -p 55432 -U postgres -d member_space_lab -c "select version()"
 PostgreSQL 16.15 (Ubuntu 16.15-0ubuntu0.24.04.1) on aarch64-unknown-linux-gnu, compiled by gcc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0, 64-bit
```

> 原始输出留档在 `data/logs/pg-version.txt`；客户端 `psql --version` ⇒
> `psql (PostgreSQL) 16.15 (Ubuntu 16.15-0ubuntu0.24.04.1)`。

### 1.2 口径（基线与调优两轮**完全一致**）

- **同机、同数据、同脚本**：同一台机器、同一份固定种子（`BENCH_SEED=20261202`）的
  **虚构**数据、同一个压测脚本；每一轮开始前都会重新清空并写入种子数据 +
  `VACUUM ANALYZE`（两轮起始状态一致）；
- **150 并发闭环用户**（含第 150 个请求）：每个用户发一个请求、等它完整回来再发下一个；
- **请求比例固定 80% 读 / 20% 写**（无脱敏现网值 ⇒ 固定比例，两轮不得改）；
- **预热 120 秒，正式 3 轮 × 600 秒**；
- **P95**：请求发出到完整收包的耗时，nearest-rank `k = ceil(0.95 × n)`，升序取第 k 项
  （1 起算）；n = 0 记 N/A；
- **HTTP ≥ 400、传输错误、超时**都计入耗时与错误率；客户端校验失败剔除；
- **连接等待**：SQLAlchemy checkout → 取到连接（毫秒），由服务端在响应头回传
  （`X-DB-Wait-Ms`）⇒ 只统计**成功 checkout**，池超时单列并计失败；
- **每轮先算均值 / P95 / 最大值，三轮取中位数**（排序取第 2 个）；
- **错误率** = 失败请求数 ÷ 发起请求数；**降幅** = (调优后 − 调优前) ÷ 调优前。

### 1.3 假设与边界（**必须写清楚，否则数字会被误读**）

1. **数据库服务时间是注入的**：实验机只有 4 核，应用、压测客户端、数据库**同机**
   ⇒ 若查询都是亚毫秒级，瓶颈会落在 CPU 上，连接池永远等不到排队
   （实测：未注入时连接等待均值 ≈ 0.16ms ⇒ 调池参数看不出差别）。
   为此实验台用 `BENCH_DB_WORK_MS=150`（`pg_sleep`）在**持有连接**的前提下注入
   **固定**的数据库服务时间，模拟「数据库在独立机器上、每次查询要等」的情形。
   ⚠️ **两轮取值完全相同**（隔离变量）⇒ **可比的是两轮之间的相对差异**，
   **绝对耗时不代表生产**。
2. **实验台参数参照 8 GiB / 4 worker 的私有化实验机**，**不是现网声明**；
   上生产前必须按实机的 CPU、内存与「进程数 × (pool_size + max_overflow)」预算换算。
3. **S2-INFRA 未合入**：本单用**同版本 PostgreSQL 16 本地实例**作替身
   （README 标明了替换点），未采集现网参数 ⇒ 报告中所有数值都是**实验机实测**。
4. **数据全部虚构**：100 家虚构会员企业 × 每家 20 条虚构记录，无真实个人信息或企业信息。
5. **压测端与被测端同机**：客户端 CPU 会与 API 进程争抢 4 个核 ⇒ 绝对吞吐受限于
   整条链路；两轮同机同负载 ⇒ 对**相对差异**无影响。

---

## 2. 参数矩阵（调整值与依据）

> ⚠️ **每个候选值只有一个受控来源**：应用侧参数在 `config/baseline.env` /
> `config/tuned.env`，数据库侧参数在 `config/postgresql.baseline.conf.example` /
> `config/postgresql.conf.example`；**Python 代码里没有候选值字面量**
> （由 `tests/perf/test_hardcoded_values.py` 用 AST 扫描把关）。

| 参数 | 基线值 | 调优值 | 作用域 / 单位 | 依据 | 生效方式 | 回滚值 |
|---|---|---|---|---|---|---|
| `DB_POOL_SIZE` | 5 | **15** | 每 API 进程的常驻连接数 | 150 并发下实测**连接等待排队**（基线等待均值 227.462 ms、P95 287.172 ms，见 §4.2）：常驻连接太少 ⇒ 请求在池队列上排队；调到 15 后每 worker 可同时服务 15 个在途查询 | 环境变量（`config/*.env`） | 5 |
| `DB_MAX_OVERFLOW` | 10 | **5** | 每 API 进程的溢出连接数 | 溢出连接**每次用完即销毁**（不常驻）⇒ 数量大 ⇒ 连接反复新建/销毁（实测基线峰值 61 个连接里大量是溢出连接），且把「每 worker 池上界」从 15 抬到 20；改成 5 后上界 = 15 + 5 = **20**（4 worker ⇒ 80 ≤ `max_connections` 120） | 环境变量（`config/*.env`） | 10 |
| `DB_POOL_TIMEOUT_SECONDS` | 30 | **30**（不变） | 秒 | **固定失败阈值**（隔离变量）：池耗尽超过 30s 才判失败；两轮相同 ⇒ 错误率差异只来自池大小 | 环境变量（`config/*.env`） | 30 |
| `DB_POOL_RECYCLE_SECONDS` | 1800 | **1800**（不变） | 秒 | **控制连接生命周期**（隔离变量）：与 pgbouncer/中间件 30 分钟空闲回收对齐，避免长连接被中间设备掐断；两轮相同 | 环境变量（`config/*.env`） | 1800 |
| `API_WORKERS` | 4 | **4**（不变） | API 进程数 | **隔离变量**：worker 数不变 ⇒ 差异只能来自连接池与数据库参数 | 环境变量（`config/*.env`） | 4 |
| `max_connections` | 100 | **120** | PostgreSQL 全局连接数 | 连接预算：4 worker × 20 = **80**，再留 40 给运维/迁移/监控与 PG 预留的超级用户连接 ⇒ 120 足够且留有余量 | `postgresql.conf`（`config/postgresql*.conf.example`）→ **重启** | 100 |
| `shared_buffers` | 2GB | **2GB**（不变） | PostgreSQL 共享内存 | 8 GiB 内存的约 25%（PostgreSQL 官方建议 25%）；本轮**保持不变**以隔离变量；实测缓存命中率 99.96% ⇒ 已足够 | `postgresql.conf` → **重启** | 2GB |
| `work_mem` | 4MB | **8MB** | 每个排序/哈希节点内存 | 并发查询内存预算：120 连接 × 8MB × 2 个内存节点 ≈ 1.9GB（8 GiB 机器的约 24%）；实测同一条排序查询在 4MB 下**落盘**（`external merge Disk`）、8MB 下**全内存**（`quicksort Memory`）⇒ 排序耗时 40ms → 29ms | `postgresql.conf` → **重启** | 4MB |

### 2.1 连接预算（为什么 `max_connections` 取 120）

| 场景 | 每 worker 池上界 | worker 数 | 应用侧连接上界 | `max_connections` | 余量 |
|---|---|---|---|---|---|
| 基线 | `pool_size` 5 + `max_overflow` 10 = 15 | 4 | 60 | 100 | 40 |
| 调优后 | 15 + 5 = **20** | 4 | **80** | **120** | 40 |

- 调优后**实测**数据库连接峰值 **81**（含压测端 1 个采样连接）≤ 120 ⇒ 有余量 ✓；
- 基线实测峰值 **61** ≤ 100 ✓；
- PG 自身还要留 3 个超级用户连接（`superuser_reserved_connections`），故余量按 40 计。

### 2.2 内存预算

| 项 | 调优后 | 说明 |
|---|---|---|
| `shared_buffers` | 2GB | 8 GiB 的 25% |
| `work_mem` 最坏情况 | 120 × 8MB × 2 ≈ 1.9GB | 每连接的排序/哈希节点 |
| 合计最坏 | ≈ 3.9GB | 8 GiB 的约 49% ⇒ 留得住 |

---

## 3. 复算口径（评审可自己复算）

- **请求 P95**：每轮请求耗时升序，`k = ceil(0.95 × n)`，取第 k 项（1 起算）；n=0 记 N/A；
  HTTP 错误与超时按**实际耗时**纳入 P95，客户端校验失败剔除。
- **连接等待**：每轮先算均值、P95、最大值（**只含成功 checkout**），再把三轮排序取
  第 2 个值作为中位数；池超时次数单列并计失败。
- **错误率** = 失败数 ÷ 发起数；**降幅** = (候选 − 基线) ÷ 基线，基线为 0 记 N/A。
- 原始逐轮数据：[data/benchmark_results.csv](../data/benchmark_results.csv)；
  汇总：[data/comparison.csv](../data/comparison.csv)。

---

## 4. 结果（150 并发）

### 4.1 逐轮原始数据

原始文件：[data/benchmark_results.csv](../data/benchmark_results.csv)（两场景 × 3 轮，
`concurrency=150`、预热 120 秒、每轮 600 秒）。

| 场景 | 轮次 | 并发 | 样本数 | 错误数 | P95 (ms) | 等待均值 (ms) | 等待 P95 (ms) | 等待最大 (ms) | 错误率 | PG 连接峰值 | `max_connections` |
|---|---|---|---|---|---|---|---|---|---|---|---|
| baseline | 1 | 150 | 235921 | 0 | 441.428 | 227.478 | 287.172 | 755.047 | 0.000000 | 61 | 100 |
| baseline | 2 | 150 | 235976 | 0 | 439.167 | 227.462 | 285.029 | 913.877 | 0.000000 | 61 | 100 |
| baseline | 3 | 150 | 236054 | 0 | 442.332 | 227.438 | 288.379 | 816.197 | 0.000000 | 61 | 100 |
| tuned | 1 | 150 | 314840 | 0 | 301.363 | 132.131 | 147.444 | 441.958 | 0.000000 | 82 | 120 |
| tuned | 2 | 150 | 314861 | 0 | 301.064 | 132.127 | 147.228 | 440.634 | 0.000000 | 82 | 120 |
| tuned | 3 | 150 | 314815 | 0 | 301.438 | 132.133 | 147.531 | 578.386 | 0.000000 | 82 | 120 |

> **连接峰值没有撞上上限**：基线峰值 61 ≤ `max_connections` 100；调优后峰值 82 ≤ 120
> ⇒ 说明「池上界 4 × 20 = 80」+ 压测端 1 个采样连接 ≈ 81~82，与预算一致 ✓。

### 4.2 前后对比（三轮取中位数）

汇总文件：[data/comparison.csv](../data/comparison.csv)。

| 指标 | 调优前（baseline） | 调优后（tuned） | 降幅 | 结论 |
|---|---|---|---|---|
| 请求 P95（发请求→完整收包） | 441.428 ms | 301.363 ms | **−31.73%** | 改善 |
| 连接等待均值（checkout→取到连接） | 227.462 ms | 132.131 ms | **−41.91%** | 改善 |
| 连接等待 P95 | 287.172 ms | 147.444 ms | **−48.66%** | 改善 |
| 连接等待最大值 | 816.197 ms | 441.958 ms | **−45.85%** | 改善 |
| 错误率（失败数÷发起数） | 0.000000 | 0.000000 | N/A（基线为 0） | 两轮均无失败 |

> 复算方式：`python scripts/run_benchmark.py --summarize --input data/benchmark_results.csv
> --output data/comparison.csv`（可重复执行，结果与仓库里的一致 ⇒ 见 §4.6 的复核记录）。

### 4.3 结论

1. **请求 P95 下降 31.73%**（441.428 ms → 301.363 ms）：符合预期——池的常驻连接从 5 提到 15
   后，同一批并发用户不再在池队列上久等。
2. **连接等待均值下降 41.91%、P95 下降 48.66%**：等待从「排队等连接」变成「短暂交接」。
   基线的等待（227 ms）已经接近注入的数据库服务时间（150 ms）+ 排队时间，说明基线**确实**
   被连接池卡住了 ⇒ 调优是有效的、不是噪声。
3. **错误率两轮都是 0**：两轮的 `pool_timeout` 都是 30 秒、都没触发池超时 ⇒ 没有靠
   「快速失败」换取 P95 的改善。
4. **吞吐同步上升**：同样 600 秒里，样本数从 ≈70.80 万（3 轮合计）涨到 ≈94.45 万
   （**+33.4%**）⇒ 调优不是把负载推迟，而是真的多扛了请求。
5. **数据库侧参数同样有据**：`work_mem` 4MB→8MB 后，同一条排序查询由
   `Sort Method: external merge Disk: 1768kB`（落盘）变为 `Sort Method: quicksort Memory: 6198kB`
   （全内存），排序耗时均值 39.74 ms → 29.16 ms（见 `data/logs/pg-param-probe-*.json`）；
   `shared_buffers` 维持 2GB（实测缓存命中率 99.99%，无继续上调的依据）。

### 4.4 数据库参数生效证据

```
# 基线（config/postgresql.baseline.conf.example）
$ bash scripts/apply_pg_config.sh config/postgresql.baseline.conf.example
restarting PostgreSQL with config/postgresql.baseline.conf.example ...
waiting for server to shut down.... done
server stopped
waiting for server to start.... done
server started
effective values:
100
2GB
4MB

# 调优（config/postgresql.conf.example）
$ bash scripts/apply_pg_config.sh config/postgresql.conf.example
restarting PostgreSQL with config/postgresql.conf.example ...
waiting for server to shut down.... done
server stopped
waiting for server to start.... done
server started
effective values:
120
2GB
8MB
```

（原始输出见 `data/logs/pg-baseline-show.txt`、`data/logs/pg-tuned-show.txt`。）

### 4.5 独立复现校验（换一台干净的机器重跑短时冒烟）

为了确认 §4.1 的数字不是某一次运行的偶然，本单在一台**重新初始化**的 PostgreSQL 16.15
实例上，用**短时冒烟口径**（预热 5 秒 / 1 轮 × 10 秒，其余口径不变）重跑了两轮：

| 场景 | 轮次 | 样本数 | P95 (ms) | 等待均值 (ms) | 等待 P95 (ms) | PG 连接峰值 |
|---|---|---|---|---|---|---|
| baseline（冒烟） | 1 | 4010 | 431.638 | 224.174 | 277.460 | 61 |
| tuned（冒烟） | 1 | 5285 | 306.704 | 130.423 | 148.668 | 81 |

与 §4.1 的正式轮次对照：**基线等待均值 224.174 vs 227.462 ms、调优后 130.423 vs 132.131 ms、
PG 连接峰值 61 vs 61、81 vs 82** ⇒ 结论在独立环境上复现 ✓（样本数少是因为轮次只跑了
10 秒，不是口径问题）。

> ⚠️ 冒烟轮的**绝对耗时不代表生产**（轮次短、缓存冷启动效应更大）；它的作用只是证明
> 「同机、同数据、同脚本」这套闭环可重复，且结论方向一致。

### 4.6 同一台机器上的**第二轮完整复现**（3 轮 × 600 秒，跑满口径）

§4.5 用短时冒烟在另一台实例上复现过；为了排除「某一轮恰好如此」的可能，又在**同一台
机器、同一个 PostgreSQL 16 实例**上把**完整口径**（预热 120 秒 + 3 轮 × 600 秒）
原样重跑了一遍（第一轮完整跑的结果已被这一轮覆盖 ⇒ 仓库里的
`data/benchmark_results.csv` 是**第二轮**的原始数据）。

| 指标 | 第一轮完整跑 | 第二轮完整跑（仓库内） | 两轮差异 |
|---|---|---|---|
| 基线 请求 P95 | 440.265 ms | 441.428 ms | +0.26% |
| 基线 连接等待均值 | 227.490 ms | 227.462 ms | −0.01% |
| 基线 连接等待 P95 | 285.951 ms | 287.172 ms | +0.43% |
| 基线 PG 连接峰值 | 61 | 61 | 0 |
| 调优后 请求 P95 | 301.467 ms | 301.363 ms | −0.03% |
| 调优后 连接等待均值 | 132.140 ms | 132.131 ms | −0.01% |
| 调优后 连接等待 P95 | 147.387 ms | 147.444 ms | +0.04% |
| 调优后 PG 连接峰值 | 81 | 82 | +1 |
| **P95 降幅** | **−31.53%** | **−31.73%** | 0.20 个百分点 |

⇒ 两轮完整跑的**降幅差异 < 0.25 个百分点**，逐项指标差异 < 0.5% ⇒ 结论**稳定可复现**，
不是偶然。

> **第一轮完整跑的原始数据也留了档** ⇒ 评审可以自己复算 §4.6 左列：
> `data/logs/benchmark_results_run1.csv`（逐轮原始数据）与
> `data/logs/comparison_run1.csv`（用它 `--summarize` 复算出来的汇总，
> 命令与输出见 `data/logs/summarize_run1.log`）。

> 复核方式：`data/benchmark_results.csv` 是第二轮的逐轮原始数据；把它重新汇总一遍
> （`python scripts/run_benchmark.py --summarize --input data/benchmark_results.csv
> --output data/comparison.csv`）得到的 `data/comparison.csv` 与仓库里的**逐字节一致**
> （本单已实测，见 `data/logs/summarize.log`）；`sha256sum -c data/SHA256SUMS` 5 行全 OK。

---

## 5. 风险与回滚

| 风险 | 说明 | 处置 |
|---|---|---|
| **池上界与 `max_connections` 打架** | 调优后 4 × 20 = 80，若 worker 数或 `max_overflow` 再涨，就会撞上 `max_connections` ⇒ 应用报 `too many clients` | 上线前用「进程数 × (pool_size + max_overflow)」重算，并留 ≥ 30% 余量；本单已把它写进参数矩阵 |
| **`work_mem` 放大内存占用** | `max_connections × work_mem × 节点数` 是最坏情况；连接数或 `work_mem` 再涨就会挤爆内存 | 两轮实测内存有余量；上线前按实机内存复核（表格见 2.2） |
| **实验台注入的数据库服务时间** | 绝对耗时不代表生产 | 只用**相对差异**做结论；上线前在真实规格机器上用真实业务查询复测 |
| **压测端与被测端同机** | 4 核被三方争抢 | 两轮同机同负载 ⇒ 相对差异有效；正式压测建议把客户端挪到独立机器 |
| **`pool_recycle` 与中间设备** | 私有化部署常有 LVS/Nginx/云负载均衡，空闲连接可能被掐断 | `DB_POOL_RECYCLE_SECONDS=1800` 对齐常见的 30 分钟空闲回收；如与中间设备超时不一致需同步调整 |
| **回滚** | 任意一项都可单独回退 | 应用侧：把 `config/tuned.env` 换回 `config/baseline.env`（或改环境变量）并重启 API；数据库侧：换回 `config/postgresql.baseline.conf.example` 并重启 PostgreSQL（见 `scripts/apply_pg_config.sh`） |

### 5.1 回滚步骤（实测过）

```bash
# 应用侧
cp config/baseline.env config/current.env && 重启 API 进程
# 数据库侧
bash scripts/apply_pg_config.sh config/postgresql.baseline.conf.example
# 核验
psql "$APP_DATABASE_URL" -Atc "show max_connections; show shared_buffers; show work_mem"
python scripts/run_benchmark.py --show-config --env-file config/baseline.env
```

---

## 6. 文件清单

| 文件 | 作用 |
|---|---|
| `config/baseline.env` | 基线应用侧配置（调优前） |
| `config/tuned.env` | 调优后应用侧配置 |
| `config/postgresql.baseline.conf.example` | 基线数据库参数 |
| `config/postgresql.conf.example` | 调优后数据库参数 |
| `bench_app/` | 压测实验台（模型 / 配置 / 引擎探针 / FastAPI 接口桩） |
| `migrations/versions/0004_create_bench_lab_tables.py` | 实验表迁移（`lab_tenants` / `lab_records`） |
| `scripts/seed_lab.py` | 迁移 + 固定种子虚构数据 |
| `scripts/run_benchmark.py` | 压测与汇总 |
| `scripts/pg_param_probe.py` | 数据库参数对照探针（`work_mem` 排序落盘/内存） |
| `scripts/apply_pg_config.sh` | 挂载数据库参数文件并重启 |
| `scripts/run_all_benchmarks.sh` | 一键跑完「基线 → 调优 → 对比」 |
| `data/benchmark_results.csv` | 逐轮原始数据 |
| `data/comparison.csv` | 前后对比（5 项指标） |
| `data/logs/` | 服务日志、压测日志、参数探针输出、`SHOW` 输出、服务端版本行、**第一轮完整跑的原始数据**（`benchmark_results_run1.csv` / `comparison_run1.csv`）、测试命令输出 |
| `data/SHA256SUMS` | 交付物校验和 |
