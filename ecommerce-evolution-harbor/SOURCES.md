# 来源与授权说明（SOURCES）

## 声明

- 本目录 `ecommerce-evolution-harbor/` 下全部源码、SQL 迁移、判分器、测试与文档均为订单 17111（2026-12-28）原创编写，来源可追溯至本仓库提交历史。
- 所有订单/SKU/库存数据均为 `env/seed.py` 以固定种子 `17111*10+round` 生成的虚构数据（`FICT-` 前缀、确定性时间戳），属于合成数据；无真实生产数据、无真实个人信息、无有效凭证。
- 授权：代码与文档采用 MIT 许可证；虚构数据采用 CC0-1.0；允许用于 AI 模型训练与评测，允许改写与再分发。详见 `LICENSE.md`。
- 第三方运行依赖（`postgres:16-alpine` 镜像、Python 标准库、`pytest`、`psycopg`、`tiktoken`）不随本目录再分发，仅由评审环境按需安装/拉取。

## 逐文件清单

| 文件 | 来源 | 许可证 | 允许训练 | 允许改写 | 说明 |
| --- | --- | --- | --- | --- | --- |
| `AUDIT.md` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 模型试做记录与反作弊审计表（与 trial_log.json 数值一致） |
| `DEPENDENCY.md` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | Mermaid 子任务依赖图与依赖表 |
| `LICENSE.md` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | MIT（代码/文档）+ CC0-1.0（虚构数据）+ AI 训练与改写授权 |
| `MILESTONES.md` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 里程碑 M0-M5 拆解、检查点命令与实测输出、时间预算 |
| `SOURCES.md` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 本文件：逐文件来源、许可证、允许训练与改写说明 |
| `TASK.md` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | Harbor 任务说明：三轮需求、环境、提交契约、判分命令与完成判据 |
| `env/docker-compose.yml` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | PostgreSQL 16-alpine 服务，宿主端口 55432，挂载 init.sql |
| `env/init.sql` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 初始 schema：仅 orders(order_id) 骨架，保证空提交失败 |
| `env/seed.py` | 原创（订单 17111，2026-12-28） | MIT（生成数据 CC0-1.0） | 是 | 是 | 确定性虚构种子生成器（固定种子 17111*10+round，FICT- 前缀） |
| `grader/__init__.py` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 原创交付物 |
| `grader/audit/trial_log.json` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 模型试做原始日志：时间戳、时长、tiktoken tokens、文件 sha256、判分结果 |
| `grader/checks/__init__.py` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 原创交付物 |
| `grader/checks/runner.py` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 9 个行为判例：schema/审计/库存/并发/回滚，不比对哈希或参考解内容 |
| `grader/checks/test_docs_consistency.py` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 验收标准 4/5/6 测试：里程碑/依赖图/试做日志一致/反作弊扫描/根 README 索引 |
| `grader/checks/test_empty_submission_fails.py` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 验收标准 2 测试：空提交退出码 1 且 9/9 FAIL |
| `grader/checks/test_env_structure_complete.py` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 验收标准 1 测试：目录结构/端口一致/初始骨架/AST 无硬编码/三轮任务说明 |
| `grader/checks/test_mutant_report_exists.py` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 验收标准 3 测试：变异报告结构/阈值 0.85/存活说明 |
| `grader/checks/test_reference_solution_passes.py` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 验收标准 2 测试：参考解 9/9 PASS + 里程碑子集 + down 回滚 |
| `grader/checks/test_sources_license_and_seed_provenance.py` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 验收标准 6 测试：SOURCES 覆盖全部文件、LICENSE 授权、种子虚构且确定性 |
| `grader/grade.py` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 判分 CLI：--reference/--empty/--submission，--backend sqlite|postgres |
| `grader/local_fallback.py` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | SQLite 同构兜底与 PostgreSQL 临时库后端 |
| `grader/mutants/README.md` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 变异算子、mutmut 兼容说明、复现命令与存活体合理性 |
| `grader/mutants/report.json` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 变异测试实测报告：22 killed / 1 survived，score 0.9565 |
| `grader/mutants/run_mutants.py` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 变异测试驱动：23 个 Python+SQL 变异体，输出 report.json |
| `pytest.ini` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | pytest 配置：testpaths=grader/checks，pythonpath=.，8 个判例 |
| `reference/api/__init__.py` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 参考解公开接口导出 |
| `reference/api/db.py` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | SQLite BEGIN IMMEDIATE / PostgreSQL 显式事务封装 |
| `reference/api/errors.py` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 领域错误类型（ApiError 及子类） |
| `reference/api/inventory.py` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 库存预占/释放/行锁/唯一约束/幂等种子 |
| `reference/api/orders.py` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 订单创建/校验/状态机/审计事件追加 |
| `reference/api/validation.py` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 入参校验与 UTC ISO-8601 规范化 |
| `reference/migrations/001_orders_baseline.down.sql` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | Round 1 回滚：恢复 orders(order_id) 骨架 |
| `reference/migrations/001_orders_baseline.up.sql` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | Round 1：完整 orders 表 + CHECK 约束 + 索引 |
| `reference/migrations/002_order_events.down.sql` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | Round 2 回滚：删除 order_events |
| `reference/migrations/002_order_events.up.sql` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | Round 2：order_events 审计表（PK/FK/CHECK/索引） |
| `reference/migrations/003_sku_inventory.down.sql` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | Round 3 回滚：删除预占表与库存表 |
| `reference/migrations/003_sku_inventory.up.sql` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | Round 3：sku_inventory 与 inventory_reservations（UNIQUE + CHECK + FK） |
| `../docs/orders/17111.md` | 原创（订单 17111，2026-12-28） | MIT | 是 | 是 | 本单交付说明（根 README 索引指向此文件） |

## 第三方组件许可证（未再分发）

| 组件 | 来源 | 许可证 | 用途 |
| --- | --- | --- | --- |
| postgres:16-alpine 镜像 | Docker Hub 官方镜像 | PostgreSQL License | 启动本地 PostgreSQL 16（端口 55432） |
| Python 3.11+ 标准库（sqlite3 等） | python.org | PSF License | 参考解与判分器运行时 |
| pytest 8.3.5 | pytest.org | MIT | 运行 grader/checks 判例 |
| psycopg 3.3.11 | psycopg.org | LGPL-3.0-or-later | 仅 PostgreSQL 后端判分时按需导入 |
| tiktoken（cl100k_base） | openai/tiktoken | MIT | 仅模型试做记录 token 计数 |
