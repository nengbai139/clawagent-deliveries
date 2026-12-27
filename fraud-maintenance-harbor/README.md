# 风控反欺诈 · 多轮需求演进的持续维护（Harbor 任务环境）

## 场景

消费金融风控规则库与评分引擎的 4 轮需求演进（规则阈值调整 → 关联特征 → 并发扣减上限 →
审计追溯字段）。全部数据为本地虚构种子数据，无外部账号/服务依赖。

## 技术栈与环境

- Python 3.11+（实测 3.12.3）
- SQLite 3.42+（实测 3.45.1，`002.down` 使用 `DROP COLUMN`）
- pytest 8+（实测 9.2.0）
- mutmut 3.0+（实测 3.10.0，仅用于生成 `tests/mutation_report.md`）
- 无端口、无环境变量、无外部网络依赖；规则阈值等配置全部存于 SQLite `rules` 表，
  修改后对下一次调用立即生效，回滚用 `env/migrations/*.down.sql` 或恢复 `rules` 行。

## 目录

```text
fraud-maintenance-harbor/
├── README.md
├── task/brief.md                 # 任务说明与四轮演进规格
├── task/milestones.md            # M1-M5 里程碑、检查点、检查命令
├── task/dependency-graph.md      # Mermaid 依赖图
├── env/schema.sql                # 最终结构（等价 001+002）
├── env/migrate.py                # 迁移运行器（up/down）
├── env/seed.py                   # 确定性虚构种子数据
├── env/migrations/
│   ├── 001_init.up.sql
│   ├── 001_init.down.sql
│   ├── 002_add_audit.up.sql
│   └── 002_add_audit.down.sql
├── solution/scoring_engine.py    # 参考解
├── tests/grader.py               # 判分入口（6x10=60）
├── tests/test_scoring.py         # 6 个判分场景测试函数
├── tests/dbutil.py / conftest.py # 测试辅助（SQLite / 模块加载）
├── tests/test_env.py             # 交付标准 1：环境/迁移/种子可复现
├── tests/test_grader.py          # 交付标准 2：参考解 60，空/作弊 0
├── tests/mutation_report.md      # 交付标准 3：变异测试报告
├── tests/test_docs.py            # 交付标准 4：里程碑/依赖图校验
├── tests/test_audit_records.py   # 交付标准 5：模型试做/反作弊审计校验
├── tests/test_sources.py         # 交付标准 6：来源与授权完整性
├── tests/verify_grader.py        # 判分脚本 SHA-256 校验
├── tests/EXPECTED_GRADER_SHA256  # 判分脚本冻结摘要
├── tests/freeze_hashes.py        # 测试/判分源码摘要刷新工具
├── audit/model_trial.md          # 模型试做记录
├── audit/anti_cheat_audit.md     # 反作弊审计记录
├── audit/fixtures/               # 空提交/硬编码/篡改判分脚本夹具
└── LICENSE.sources.md            # 来源与授权清单
```

## 快速开始（全新空库）

```bash
cd fraud-maintenance-harbor
python env/migrate.py --db fraud.db up
python env/seed.py --db fraud.db --seed 202608122
python tests/grader.py
python -m pytest tests/ -v
```

等价的手工 SQL 命令（装有 `sqlite3` CLI 时）：

```bash
sqlite3 fraud.db < env/migrations/001_init.up.sql
sqlite3 fraud.db < env/migrations/002_add_audit.up.sql
```

预期入口输出：`tests/grader.py` 对参考解输出 `TOTAL: 60/60`；对
`audit/fixtures/empty_solution.py` 输出 `TOTAL: 0/60`，退出码 0。
判分每类场景重复 3 次取中位数，并执行随机化动态探针，防止硬编码夹具答案。
测试源码 SHA-256 冻结在 `tests/grader.py::FROZEN_TEST_HASHES`；修改测试文件即判 0 分。
`tests/verify_grader.py` 用于核对判分脚本与 `EXPECTED_GRADER_SHA256` 一致。

## 演进轮次索引

| 轮次 | 需求 | 接口 | 判分场景（各 10 分） |
|------|------|------|----------------------|
| 1 | 规则阈值调整 | `apply_rule`、`decision_for_score` | `test_rule_threshold_boundaries` |
| 2 | 新增关联特征 | `aggregate_risk` | `test_aggregate_related_features`、`test_empty_user_zero_history` |
| 3 | 并发扣减上限 | `insert_transaction`、`check_concurrency_limit` | `test_concurrent_same_user_cap`、`test_duplicate_txn_id_rejected` |
| 4 | 审计追溯字段 | `write_audit`、`default_audit_version`、`process_transaction` | `test_audit_trace_fields` |

## 判分口径

- 6 类场景 × 10 分 = 60 分；每类运行 3 次取中位数（全过得 10 分）。
- 每类再执行一次随机化动态探针，探针失败则该项 0 分。
- 空文件/缺失解答直接 0 分；测试源码被改动（摘要不匹配）总分 0。
- 详细规格见 `task/brief.md`，里程碑与检查命令见 `task/milestones.md`。
