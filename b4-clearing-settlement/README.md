# b4-clearing-settlement · 支付清结算·性能与容量工程（Harbor 任务包）

订单 17028 交付物。本目录是一道可复现的 Harbor 任务环境：给定 PostgreSQL 迁移链与判分测试，
要求实现「订单 → 清分 → 结算 → 对账」核心链路，并满足并发正确性、幂等与容量要求。

## 技术栈与环境

| 项 | 交付约定（compose） | 本地复核实际版本 |
|---|---|---|
| 语言 | Python 3.11 | Python 3.12.3 |
| 数据库 | PostgreSQL 15（`postgres:15`，映射 `55433:5432`） | PostgreSQL 16.16（本地实例，监听 `127.0.0.1:55433`） |
| 驱动 | psycopg2-binary >= 2.9（同步驱动，无 ORM） | psycopg2 2.9.13 |
| 测试 | pytest >= 8.0 | pytest 9.2.0 |
| YAML 解析（验收测试） | PyYAML >= 6.0 | PyYAML 6.0.1 |
| 平台 | Docker Compose v2 / Linux | Linux-6.8.0-124-generic-aarch64-with-glibc2.39 |

无 ORM：表结构由 `migrations/V1__init_tables.sql` 直接建表（`accounts` / `orders` / `clearing_records` /
`settlement_records` / `reconciliation_alerts` / `schema_migrations`），业务数据全部虚构。

## 快速开始（端口 55433，三处一致）

```bash
cd b4-clearing-settlement
python3 -m venv .venv && . .venv/bin/activate
python3 -m pip install -r requirements-dev.txt
docker compose up -d              # 启动 db(postgres:15, 55433->5432) 与 app
sh migrations/up.sh               # 应用 V1__init_tables.sql + V2__seed_data.sql（空库可重复执行）
sh grading/run.sh                 # 判分：参考解 7/7 PASS；等价于 pytest grading/grading_tests.py -q
```

- 宿主机连接串：`postgresql://clearing:clearing@127.0.0.1:55433/clearing`（`README.md`、`harbor/task.yaml`、
  `docker-compose.yml` 均为此端口/库名）。
- 容器内连接串：`postgresql://clearing:clearing@db:5432/clearing`（`docker-compose.yml` 的 `app` 环境变量）。
- 没有宿主机 `psql` 时，`migrations/up.sh` / `down.sh` 自动退回 `docker compose exec -T db psql ...`。
- 本地无 Docker 时可用本机 PostgreSQL：建 `clearing` 角色/库并监听 `127.0.0.1:55433`，其余命令不变。
- 未激活虚拟环境时可用 `PYTHON=/path/to/venv/bin/python sh grading/run.sh` 指定解释器。

## 目录结构

```text
b4-clearing-settlement/
├── README.md
├── LICENSE / LICENSE.assets.md
├── Dockerfile / docker-compose.yml / requirements*.txt
├── harbor/task.yaml                     # Harbor 任务定义（端口/资源/判分/交付物索引）
├── harbor/instruction.md                # 任务说明与模块接口契约
├── migrations/{V1__init_tables.sql,V2__seed_data.sql,up.sh,down.sh}
├── solution/src/{config,txn_lock,clearing_service,settlement_service,recon_service}.py
├── solution/tests/test_clearing.py      # 参考解自测
├── grading/{grading_tests.py,run_grading.py,run.sh}
├── mutation/{run_mutation.py,results.json,report.md,run_log.txt}
├── milestones/plan.md                   # Mermaid 依赖图 + 5 里程碑检查点
├── audit/model_trial.md                 # 模型试做记录 + 反作弊审计
├── scripts/{check_no_hardcode.py,bench_capacity.py}
└── tests_acceptance/test_deliverables.py
```

## 参数与配置载体（可回滚，无硬编码）

所有参数由 `solution/src/config.py` 从环境变量读取（`load_settings()`），其它模块不得硬编码连接串/端口/调优值。

| 环境变量 | 默认值（回滚值） | 作用 | 生效方式 |
|---|---|---|---|
| `DATABASE_URL` | `postgresql://clearing:clearing@127.0.0.1:55433/clearing` | 数据库连接串 | 每次服务调用经 `load_settings()` 读取当前进程环境；修改后需重启进程/容器（`docker compose up -d --force-recreate app`） |
| `CLEARING_BATCH_SIZE` | `200` | 单次清分扫描订单上限 | 同上；也可用 `clear_pending_orders(batch_size=...)` 单次覆盖 |
| `TXN_LOCK_TIMEOUT_MS` | `5000` | 单事务 `lock_timeout`（毫秒） | 同上 |
| `TXN_MAX_RETRIES` | `3` | 死锁/序列化失败重试次数 | 同上 |

回滚：把环境变量改回上表默认值并重启进程/容器即可；代码中默认值只在 `config.py` 一处定义。
AST 扫描证明（`scripts/check_no_hardcode.py`）检查：非 `config.py` 无连接串/主机/端口/密码字面量、
无 `os.environ` 读取、`psycopg2.connect()` 只接受 `settings.database_url`、无 `"<n>ms"` 调优字面量。

```text
scanned_files=5
  clearing_service.py
  config.py
  recon_service.py
  settlement_service.py
  txn_lock.py
findings=0
RESULT: PASS
```

## 运行测试与判分

```bash
# 1) 参考解自测（全新迁移库）
python3 -m pytest solution/tests/test_clearing.py -q

# 2) 判分：参考解 7/7 PASS（退出码 0）
sh grading/run.sh

# 3) 判分：空提交 0/7 FAIL（退出码 1）
EMPTY=$(mktemp -d)
SUBMISSION_SRC="$EMPTY" sh grading/run.sh; echo "exit=$?"
rm -rf "$EMPTY"

# 4) 变异测试重跑（约 40s；结果写 mutation/results.json、report.md 与 run_log.txt）
python3 mutation/run_mutation.py

# 5) 验收标准自动化测试（会创建并删除临时空库，需数据库可连接）
python3 -m pytest tests_acceptance/test_deliverables.py -q

# 6) 性能与容量实测（7 轮，中位数/P95/错误率）
python3 scripts/bench_capacity.py
```

## 验收标准 ↔ 测试

| 验收标准 | 测试文件/函数全名 |
|---|---|
| 标准 1：Harbor 任务环境（任务说明/环境/参考解/判分测试）齐全、可稳定复现 | `tests_acceptance/test_deliverables.py::test_ac1_task_environment_complete_and_reproducible` |
| 标准 2：参考解通过判分，空提交不通过 | `tests_acceptance/test_deliverables.py::test_ac2_reference_passes_and_empty_fails` |
| 标准 3：测试经变异测试验证并附结果（杀死率 ≥ 80%，逐变异体经 `grading/grading_tests.py` 验证） | `tests_acceptance/test_deliverables.py::test_ac3_mutation_kill_rate_meets_threshold`；`tests_acceptance/test_deliverables.py::test_ac3b_live_mutant_fails_grading_tests` |
| 标准 4：里程碑拆解、依赖图、各里程碑检查点 | `tests_acceptance/test_deliverables.py::test_ac4_milestones_plan_and_dependency_graph`；`tests_acceptance/test_deliverables.py::test_ac4_delivery_doc_shows_dependency_graph_and_checkpoints` |
| 标准 5：模型试做与反作弊审计记录 | `tests_acceptance/test_deliverables.py::test_ac5_model_trial_and_anticheat_audit_complete` |
| 标准 6：来源与授权说明 | `tests_acceptance/test_deliverables.py::test_ac6_license_assets_complete_and_allows_training` |

判分测试（功能/并发口径）：`grading/grading_tests.py` 内 7 个用例，覆盖清分汇总、清分幂等与批次上限、
结算入账、重复结算拒发、并发结算单胜者与锁超时、同账户并发清分、四类对账差异。

## 实测数字摘要（本地复核环境见上）

- 判分：参考解 `7 passed` / `SCORE: 7/7` / `PASS`（退出码 0）；空提交 `7 errors` / `SCORE: 0/7` / `FAIL`（退出码 1）。
- 变异测试：基准未变异参考解跑 `grading/grading_tests.py` 为 `7 passed`（返回码 0）；24 个变异体逐个用同一判分文件执行，杀死 22（返回码均非 0）、存活 2（均为等效变异并逐条说明），杀死率 `91.67%`（阈值 ≥ 80%）；逐次原始输出见 `mutation/run_log.txt`。
- 性能与容量（7 轮中位数 / P95 / 错误率）：
  - A 批量清分 500 笔订单：median `26.41 ms`，P95 `27.78 ms`，错误率 `0.0`（7/7）；
  - B 20 并发重复结算同一清分记录：median `32.89 ms`，P95 `39.06 ms`，错误率 `0.0`（140 请求，每轮 1 成功 + 19 拒发）；
  - C 同账户 300 笔订单 / 6 worker 并发清分：median `39.10 ms`，P95 `41.26 ms`，错误率 `0.0`（无重复/无遗漏）。
- 里程碑：5 个（M1–M5），Mermaid 依赖图无环；授权表：9 行资产来源全部允许 AI 训练与改写、无真实数据。
