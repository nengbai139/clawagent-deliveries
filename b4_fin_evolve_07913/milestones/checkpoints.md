# 各里程碑检查点（订单 16926）

> 检查点在 `b4_fin_evolve_07913/` 目录下执行；默认连接串
> `postgresql://finlab:finlab@127.0.0.1:55434/fin_evolve`（与 `docker-compose.yml` 一致）。

## M1：表结构与迁移
- 命令：`pytest test/migration_test.py -v`
- 判据：4 passed；空库 up→down→up；`tables_after_down == []`；
  `account_balance` 唯一约束包含 `account_no, period`。
- 证据：`test/migration_test.py::test_v1_v2_migration_up_down_up_on_empty_database`。

## M2：跨模块服务与参考解
- 命令：`pytest test/concurrency_test.py -v`
- 判据：3 passed；跨模块（余额 7500、明细 4 行、借贷各 17500）；
  并发 10 轮×8（错误率 0%、P95 <= 500ms、余额 8000）；
  三类唯一约束冲突均抛 `PostingConflict` 且三表无残留。
- 证据：`test/concurrency_test.py` 三个测试；`verifier/run.py` 逐项明细。

## M3：判分器、测试与变异测试
- 命令：`pytest test/mutation_test.py -v && pytest verifier/run.py -v`
- 判据：变异测试 6 个变异体（删行×2、改布尔×2、改算术×1、删索引×1）杀死率 >= 80%；
  `verifier/run.py` 空提交 0 分、参考解 100 分；4 项检查均有 detail。
- 证据：`reports/mutation_report.json`、`reports/mutation_report.md`、
  `verifier/run.py` 的 3 个 pytest 用例。

## M4：模型试做与反作弊审计
- 命令：`pytest test/deliverables_test.py -v && python model_trial/measure.py`
- 判据：模型试做在隔离沙箱完成且得分 100；反作弊扫描无参考解泄漏；
  判分不按目录名硬编码（空提交放到 `reference_solution/` 目录仍 0 分，
  参考解放到 `workspace/` 目录仍 100 分）；`SOURCES.md` 覆盖全部交付文件；
  `LICENSE.md` 为 MIT 且允许 AI 训练/评测/改写。
- 证据：`AUDIT.md`、`model_trial/metrics.json`、`model_trial/trial_score.json`。
