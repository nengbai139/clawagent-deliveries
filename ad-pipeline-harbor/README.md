# Harbor 任务环境 · 广告投放 · 数据管道重构（订单 #17372）

本目录是一个可离线复现的 Harbor 任务包：给定虚构广告投放种子数据，要求从空提交实现
`up/down` 迁移链与 5 轮中位数聚合管道，并由判分测试、变异测试、模型试做与反作弊审计共同验收。

## 1. 环境与版本

- 语言/运行时：Python `>=3.11`（实测 `Python 3.12.3`），标准库 `sqlite3`（SQLite `3.45.1`），无 ORM
- 测试/计算依赖：`pytest 8.1.0`、`numpy 2.5.5`
- 平台：实测 `Linux-6.8.0-124-generic-aarch64-with-glibc2.39`（x86_64 同样可用）
- 无外部服务、无网络依赖、无数据库账号、无密钥、无监听端口；数据库为本地 SQLite 文件

## 2. 快速开始

```bash
cd ad-pipeline-harbor
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1) 准备环境：生成确定性虚构种子 + 创建空 SQLite 库
bash environment/setup.sh

# 2) 参考解端到端（up → run → down）
python3 solution/migrate.py up --db data/ad_pipeline.db --seed data/seed_data.json
python3 solution/pipeline.py run --db data/ad_pipeline.db
python3 solution/migrate.py down --db data/ad_pipeline.db

# 3) 测试与判分
pytest tests/ -v
python3 scoring/judge.py --solution solution/   # 输出 YES，退出码 0
python3 scoring/judge.py --solution empty/      # 输出 NO，退出码 1

# 4) 变异测试与配置 AST 扫描（复跑证据）
python3 scoring/mutate.py --solution solution --tests tests/test_pipeline.py \
  --report tests/mutation_report.md --json tests/mutation_results.json
python3 scoring/config_scan.py --solution solution
```

> 说明：原投标方案中的 MutPy 0.6.1 不支持 Python 3.12，变异测试由标准库 AST 实现
> `scoring/mutate.py` 完成，算子包括比较/算术/布尔运算替换、取反删除、常量替换；
> 实测 53 个变异体全部被杀死（100.0%），详见 `tests/mutation_report.md`。

## 3. 任务入口

| 路径 | 内容 |
|---|---|
| `task/brief.md` | 任务说明、表结构、`migrate.py` / `pipeline.py` 接口契约、配置与验收 |
| `task/milestones.md` | M1–M6 里程碑拆解、依赖、量化检查点、时间戳/等待时长/token 记录 |
| `task/dependency-graph.md` | Mermaid 子任务依赖图（与 `milestones.md` 一致） |
| `environment/setup.sh` | 一键生成 `data/seed_data.json` 与空 `data/ad_pipeline.db` |
| `environment/generate_seed.py` | 固定种子 20261226 的虚构种子生成器 |
| `solution/migrate.py` | 参考解：迁移 `up/down` 与种子校验 |
| `solution/pipeline.py` | 参考解：聚合、5 轮中位数、P95、日志回写 |
| `tests/` | 判分测试（迁移、管道、交付包完整性） |
| `scoring/judge.py` | 判分入口：`YES` / `NO` |
| `scoring/mutate.py` | AST 变异测试 runner |
| `scoring/config_scan.py` | 配置载体 AST 扫描（证明无硬编码） |
| `audit/model_trial.md` | 模型从空提交开始的试做记录 |
| `audit/anti_cheat.md` | 反作弊审计记录 |
| `licenses/SOURCES.md` | 素材来源、URL、许可证、training_ok / reprocess_ok |
| `empty/` | 空提交占位（用于验证判分返回 `NO`） |

## 4. 参数/配置载体与回滚

| 参数 | 载体 | 默认值 | 生效方式 | 回滚值 |
|---|---|---|---|---|
| 聚合轮数 | 环境变量 `AD_PIPELINE_ROUNDS` 或 `run_pipeline(rounds=...)` | `5` | 每次进程启动读取，无需重启服务 | 删除变量或设回 `5` |
| 种子文件 | 环境变量 `AD_PIPELINE_SEED_PATH` 或 `up(seed_path=...)` | `environment/seed_data.json` | 每次 `migrate.py up` 读取 | 删除变量 |
| 环境数据目录 | 环境变量 `AD_PIPELINE_DATA_DIR`（`setup.sh`） | `data/` | 运行 `setup.sh` 时读取 | 删除变量 |
| 判分提交目录 | `scoring/judge.py --solution` | `solution/` | 每次调用时生效 | `--solution solution/` |

AST 扫描命令（`python3 scoring/config_scan.py --solution solution`）实测：
`env_vars=["AD_PIPELINE_ROUNDS","AD_PIPELINE_SEED_PATH"]`、`env_accesses` 2 处、
`DEFAULT_ROUNDS=5`、`absolute_path_literals=[]`、`secret_like_literals=[]`。完整输出见
`../../docs/orders/17372.md` §5。

## 5. 验收标准 ↔ 文件/测试

| 验收标准 | 交付文件 | 判分测试 |
|---|---|---|
| 1. Harbor 任务环境齐全、环境可稳定复现 | `task/brief.md`、`environment/setup.sh`、`solution/`、`tests/`、`scoring/judge.py` | `tests/test_harbor_package.py::test_harbor_package_layout_and_stable_reproducibility` |
| 2. 参考解通过判分，空提交不通过 | `scoring/judge.py`、`solution/`、`empty/` | `tests/test_harbor_package.py::test_judge_returns_yes_for_reference_solution_and_no_for_empty` |
| 3. 变异测试验证并附结果（53 变异体 / 杀死 53 / 存活 0 / 100.0%） | `tests/mutation_report.md`、`tests/mutation_results.json`、`scoring/mutate.py` | `tests/test_harbor_package.py::test_mutation_report_has_at_least_10_points_and_80_percent_killed` |
| 4. 里程碑拆解、依赖图、检查点 | `task/milestones.md`、`task/dependency-graph.md` | `tests/test_harbor_package.py::test_milestones_dependency_graph_and_checkpoints` |
| 5. 模型试做与反作弊审计记录 | `audit/model_trial.md`、`audit/anti_cheat.md` | `tests/test_harbor_package.py::test_model_trial_and_anti_cheat_audit_records` |
| 6. 来源与授权说明 | `licenses/SOURCES.md` | `tests/test_harbor_package.py::test_sources_and_licenses_cover_all_artifacts` |

## 6. 数据与授权

全部广告主、计划与曝光明细均为虚构测试数据，由 `environment/generate_seed.py` 以固定种子
`20261226` 生成；详细来源、许可证与训练/改写许可见 `licenses/SOURCES.md`。
