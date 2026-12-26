# 里程碑拆解与依赖图（订单 17028 · 支付清结算）

## 依赖图

```mermaid
graph TD
    M1["M1 环境与口径准备"] --> M2["M2 迁移链与种子数据"]
    M2 --> M3["M3 参考解：清分/结算/对账"]
    M3 --> M4["M4 判分测试与空提交验证"]
    M4 --> M5["M5 变异测试与试做/合规审计"]
    M1 --> M4
```

依赖方向无环：M1 → M2 → M3 → M4 → M5，另有 M1 → M4（判分环境只依赖环境就绪，不依赖参考解）。

## 里程碑清单、检查点与通过判据

| 里程碑 | 内容 | 依赖 | 检查点（可单步复核） | 通过判据 |
|---|---|---|---|---|
| M1 环境与口径准备 | Python 3.11 + PostgreSQL 15 compose 环境、端口/连接串口径、性能指标口径（7 次中位数、P95、错误率） | 无 | `docker compose config >/dev/null`；核对 `docker-compose.yml` 暴露 `55433:5432` 与 README 连接串一致 | 配置校验退出码 0；端口/连接串/参数载体在 `docker-compose.yml`、`harbor/task.yaml`、`README.md` 三处一致 |
| M2 迁移链与种子数据 | `V1__init_tables.sql`（三业务表 + 账户/告警表 + 唯一约束）、`V2__seed_data.sql`（虚构种子）、`up.sh`/`down.sh` | M1 | 空库执行 `sh migrations/down.sh && sh migrations/up.sh` 并查询 `schema_migrations`、约束定义 | 空库可一次升级成功；`schema_migrations` 出现 `V1__init_tables`、`V2__seed_data`；重复执行 `up.sh` 幂等 |
| M3 参考解：清分/结算/对账 | `solution/src/` 五模块：配置载体、事务行锁、清分、结算、对账 | M2 | `python3 -m pytest solution/tests/test_clearing.py -q`；`python3 scripts/check_no_hardcode.py` | 参考解自测全部通过；AST 扫描 `findings=0` 且 `RESULT: PASS` |
| M4 判分测试与空提交验证 | `grading/grading_tests.py` 7 个用例 + `grading/run.sh`；覆盖清分/幂等/结算/重复拒发/并发结算/并发清分/四类对账差异 | M3、M1 | 参考解：`sh grading/run.sh`；空提交：`SUBMISSION_SRC=$(mktemp -d) sh grading/run.sh` | 参考解输出 `7 passed`、`SCORE: 7/7`、`PASS`、退出码 0；空提交输出 `SCORE: 0/7`、`FAIL`、退出码 1 |
| M5 变异测试与试做/合规审计 | `mutation/run_mutation.py` 逐变异体执行判分；`mutation/report.md`；`audit/model_trial.md`；`LICENSE.assets.md` | M4 | `python3 mutation/run_mutation.py`；查看 `mutation/results.json` 与 `mutation/report.md`；执行 `pytest tests_acceptance/test_deliverables.py -q` | 变异杀死率 ≥ 80%，残留变异体逐条有说明；模型试做记录含起止时间戳/等待时长/token/通过率/失败点分类；授权表允许训练与改写；验收测试全绿 |

## 单步验证顺序

1. M1：`docker compose up -d` 后 `pg_isready -h 127.0.0.1 -p 55433 -U clearing -d clearing`。
2. M2：`sh migrations/down.sh && sh migrations/up.sh`，期望输出迁移版本两行。
3. M3：`python3 -m pytest solution/tests/test_clearing.py -q`，期望 `4 passed`；`python3 scripts/check_no_hardcode.py`，期望 `RESULT: PASS`。
4. M4：`sh grading/run.sh`，期望 `7 passed` / `SCORE: 7/7` / `PASS`；空提交期望 `SCORE: 0/7` / `FAIL` / 退出码 1。
5. M5：`python3 mutation/run_mutation.py`，期望 `KILL_RATE >= 80%`；`pytest tests_acceptance/test_deliverables.py -q` 全绿。
