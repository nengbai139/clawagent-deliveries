# B4 故障诊断与恢复 · 医疗 EMR · Harbor 任务环境（#07948）

## 任务说明

某医院 EMR 数据库在一次夜间批量导入中断后处于故障状态。你需要完成**故障诊断与恢复**，使数据库满足以下验收目标：

1. **终止陈旧导入事务**：找出 `pg_stat_activity` 中 `application_name=emr_import_worker` 的
   `idle in transaction` 会话，终止它并释放其持有的行锁（同时回滚未提交写入）。
2. **修复重复病历号**：`patients.medical_record_no` 的唯一约束在导入前被摘除，存在 3 组重复病历号。
   同一病历号保留 `id` 最小的行，其余确定性改名为 `MRN-DUP-<id>`，并在 `emr_repair_log`
   写入 `action=dedupe_mrn, entity=patients, detail='<旧号> -> <新号>'`。
3. **隔离悬挂外键**：`encounters/diagnoses/prescriptions` 存在指向不存在父行的记录。禁止物理删除：
   按 `encounters -> diagnoses -> prescriptions` 顺序移入对应 `*_quarantine` 表（保留原字段 +
   `reason`，如 `missing patient_id=9999`），并写 `emr_repair_log(action=quarantine_orphan, ...)`。
4. **重建约束**：恢复 `uq_patients_medical_record_no` 与四个外键约束
   （`fk_encounters_patient`、`fk_diagnoses_encounter`、`fk_prescriptions_encounter`、`fk_prescriptions_patient`）。

全部数据为虚构样例（`scripts/seed_data.py` 生成），不涉及真实患者或生产数据。

## 目录结构

```text
harbor/emr-b4-07948/
├── README.md                 # 本文件：任务说明与复现步骤
├── Dockerfile / docker-compose.yml
├── db/migrations/            # 001_init / 002_fault_inject / 003_recover（含 .down.sql 回滚）
├── scripts/
│   ├── config.py             # 全部环境变量与默认值的唯一入口
│   ├── seed_data.py          # 确定性虚构种子数据
│   ├── fault_inject.py / lock_holder.py  # 三类故障注入与未提交事务/行锁
│   ├── reference_solution.py # 参考解
│   ├── migrate.py / inspect_state.py / db.py / pg_local.py
│   ├── verify_environment.py # 参考解 vs 空提交端到端验证
│   ├── run_mutation.py       # 变异测试（写 tests/mutation_report.md）
│   ├── run_ai_trial.py       # 模型试做（写 audit/ai_trial.md）
│   ├── anticheat_audit.py    # 反作弊探针（写 audit/anticheat_audit.md）
│   ├── config_scan.py        # AST 扫描：证明配置无散落硬编码
│   └── grader_entrypoint.sh
├── tests/test_grader.py      # 判分测试（19 个用例 / 61 条 assert）
├── tests/test_deliverables.py# 验收标准 1~6 自检
├── tests/mutation_report.md  # 变异测试报告
├── docs/milestones.md        # 里程碑、依赖图、检查点、时间/token 记录
└── audit/{ai_trial.md,anticheat_audit.md,sources.md,*.json}
```

## 快速开始

### 方式 A：Docker Compose（PostgreSQL 14）

```bash
cd harbor/emr-b4-07948
docker compose up --build -d
docker compose exec grader pytest tests/test_grader.py -v --tb=short
```

- 容器内 PostgreSQL 连接：`postgresql://emr:emr_local_only@postgres:5432/emr`（端口 `5432`）。
- 宿主机映射端口：`127.0.0.1:55433 -> 5432`，宿主机复核可用
  `psql "postgresql://emr:emr_local_only@127.0.0.1:55433/emr"`。
- `grader` 容器默认执行参考解后运行判分测试；`EMR_SOLUTION=empty docker compose up -d` 可复现空提交失败。

### 方式 B：本地直接运行（需要 Python 3.11+ 与 PostgreSQL 14+ 服务端二进制 `initdb/pg_ctl`）

```bash
cd harbor/emr-b4-07948
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

# 若未设置 EMR_PG_DSN，脚本会自动在 .pglocal/ 启动仅监听 127.0.0.1:55432 的一次性 PostgreSQL 集群
python scripts/verify_environment.py --quiet      # 参考解 19 passed / 空提交 16 failed
python -m pytest tests/test_grader.py -q          # 对当前已恢复库复跑判分
```

也可以显式指定已有实例：`export EMR_PG_DSN='postgresql://emr:pass@127.0.0.1:5432/emr'`。

## 环境变量与回滚（配置载体）

默认值**只存在于 `scripts/config.py`**（`python scripts/config_scan.py` 做 AST 扫描验证），
其余脚本一律通过 `config.<NAME>` 读取。环境变量在每次启动脚本/容器时生效（无需改代码）；
回滚方式 = 取消该环境变量，恢复下表的默认值。

| 变量 | 默认值 | 生效方式 | 回滚值 |
|---|---|---|---|
| `EMR_PG_DSN` | 空（使用本地托管集群） | 下次进程启动 | 取消设置 |
| `EMR_PG_HOST` / `EMR_PG_PORT` | `127.0.0.1` / `55432` | 下次进程启动 | 取消设置回到 `127.0.0.1:55432` |
| `EMR_PG_USER` / `EMR_PG_DB` | `emr` / `emr` | 下次进程启动 | 取消设置回到 `emr/emr` |
| `EMR_PG_DATA_DIR` / `EMR_PG_BIN` | `.pglocal` / 自动探测 | 下次进程启动 | 取消设置 |
| `EMR_LOCK_APP_NAME` | `emr_import_worker` | 下次进程启动 | 取消设置回到 `emr_import_worker` |
| `EMR_LOCK_WAIT_SECONDS` | `15` | 下次进程启动 | 取消设置回到 `15` |
| `EMR_TRIAL_PROTOCOL` / `EMR_TRIAL_API_BASE` / `EMR_TRIAL_API_KEY` / `EMR_TRIAL_MODEL` | `anthropic` / 空 / 空 / `deepseek-v4-flash` | `run_ai_trial.py` 启动时 | 取消设置（或加 `--offline-baseline`） |

迁移回滚：`python scripts/migrate.py down 003`（恢复故障态）、`down 002`（回到干净种子态）、
`down 001`（删全部对象）。判分测试见 `tests/test_grader.py`；
验收标准逐条对应与真实运行输出见仓库 `docs/orders/16961.md`。
