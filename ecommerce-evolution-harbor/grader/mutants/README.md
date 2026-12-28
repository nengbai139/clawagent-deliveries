# 变异测试说明

## 工具与算子

- `mutmut 3.10.0` 已在本构建环境安装验证；它只支持 Python 源码行级变异，无法覆盖本任务的
  SQL 迁移（`CHECK`/`UNIQUE`/`FK`/`PK`）且默认 pytest 进程内 runner 与「子进程判分 +
  空文件提交」的判分架构不兼容（无法追踪子进程测试覆盖）。
- 因此使用 `run_mutants.py`：Python 变异算子与 mutmut 同构（常量替换、条件取反、调用删除、
  返回值/表达式替换、状态机替换），并补充 SQL 迁移算子（约束删除/替换、down 迁移空操作）。
- 每个变异体在 `reference/` 副本上精确替换 1 处（替换前断言旧串出现次数 == 1、结果确有变化，
  防止静默未生效），再执行
  `python grader/grade.py --submission <mutant> --backend sqlite --json`。
- 判分器退出码 1 且存在失败判例 = killed；退出码 0 = survived（必须写合理性说明）。

## 复现

```bash
cd ecommerce-evolution-harbor
python grader/mutants/run_mutants.py --backend sqlite
# 单个变异体：
python grader/mutants/run_mutants.py --only orders_wrong_total
# PostgreSQL 后端（可选）：
python grader/mutants/run_mutants.py --backend postgres --dsn postgresql://harbor:harbor_local_dev_pw@localhost:55432/ecommerce
```

输出写入 `grader/mutants/report.json`。

## 实测结果（`report.json`）

- 生成时间：`report.json` 的 `generated_at`
- 总计 23 个变异体：killed 22，survived 1，`score = 0.9565`，阈值 `0.85`
- 覆盖：`api/orders.py`、`api/inventory.py`、`api/validation.py`、
  `migrations/001_orders_baseline.{up,down}.sql`、`migrations/002_order_events.up.sql`、
  `migrations/003_sku_inventory.up.sql`
- 唯一存活变异体 `inventory_skip_for_update`：把 `_for_update()` 返回的 `" FOR UPDATE"`
  置空。SQLite 兜底路径由 `BEGIN IMMEDIATE` 写事务串行化，本来就不使用 `FOR UPDATE`，
  故在 `--backend sqlite` 下行为等价；PostgreSQL 侧 TASK Round 3 仍要求在参考解中显式使用
  `SELECT ... FOR UPDATE`（迁移/SQL 文本已保留），因此判定为可接受的等价存活体。

## 判据

- 得分 >= 0.85；
- 存活项必须逐条有 `rationale`（`run_mutants.py` 对无说明的存活直接抛错，不写报告）；
- `grader/checks/test_mutant_report_exists.py::test_mutant_report_exists` 校验报告
  结构、阈值、存活说明与算子覆盖。
