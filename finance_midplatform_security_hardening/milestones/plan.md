# 里程碑拆解与检查点

> 依赖图见 `milestones/deps.mmd`（8 个节点 N1..N8，节点文字 = 对应仓库相对路径）。
> 每个检查点命令在 `finance_midplatform_security_hardening/` 目录下执行，输出 `<里程碑号>: PASS` 且退出码 0。

## 节点 → 路径对照（8 节点）

| 节点 | 对应路径 |
|------|----------|
| N1 | `workspace/schema.sql`、`workspace/seed_data.sql`、`workspace/seed.py` |
| N2 | `workspace/app.py`、`workspace/insecure_utils.py`、`workspace/migrations/up.sql`、`workspace/migrations/down.sql` |
| N3 | `verifier/run.sh`、`verifier/checks/functional_check.py`、`verifier/checks/security_check.py`、`verifier/checks/migration_check.py`、`verifier/checks/concurrency_check.py` |
| N4 | `reference_solution/app.py`、`reference_solution/secure_lib.py` |
| N5 | `migration/up.sql`、`migration/down.sql`、`reference_solution/migrations/up.sql`、`reference_solution/migrations/down.sql` |
| N6 | `verifier/mutation_test.py`、`verifier/mutation_report.txt` |
| N7 | `audit/model_trial_log.md`、`audit/anti_cheat_audit.md` |
| N8 | `SOURCES.md`、`TASK.md`、`verifier/check_sources.py` |

## 里程碑 M1：目录骨架、初始 schema 与虚构种子

- 目标：建立 `workspace/schema.sql`（`accounts`/`ledger_entries`/`sessions`）、虚构种子 `workspace/seed_data.sql` 与加载器 `workspace/seed.py`。
- 完成节点：N1。
- 检查点命令：`python3 milestones/check_milestone.py M1`
- 通过标准：schema 能在内存 SQLite 建表；种子恰好 3 个虚构账户、2 条种子流水。

## 里程碑 M2：缺陷初始工作区（故意保留缺陷）

- 目标：写入缺陷版 `workspace/app.py`、`workspace/insecure_utils.py` 与不完整迁移 `workspace/migrations/`。
- 完成节点：N2。
- 检查点命令：`python3 milestones/check_milestone.py M2`
- 通过标准：三个接口存在；`fetch_account` 对注入载荷返回记录（漏洞可复现）；`hash_secret` 使用 hashlib。

## 里程碑 M3：判分器四检查与运行入口

- 目标：实现 `verifier/run.sh`（默认 `workspace/`、`--solution` 切换）、四类检查脚本与 `verifier/requirements.txt`。
- 完成节点：N3（同时验证 N4 可被正确判分）。
- 检查点命令：`python3 milestones/check_milestone.py M3`
- 通过标准：参考解模式四项 PASS、退出码 0；空提交模式四项 FAIL、退出码非 0。

## 里程碑 M4：参考解与迁移 up/down 回滚

- 目标：实现 `reference_solution/app.py`、`reference_solution/secure_lib.py`，并与 `migration/up.sql` / `migration/down.sql` 保持同一份迁移。
- 完成节点：N4、N5。
- 检查点命令：`python3 milestones/check_milestone.py M4`
- 通过标准：参考解通过 `security_check` 与 `migration_check`；`migration/` 与 `reference_solution/migrations/` 内容一致；down 后 schema 与初始一致。

## 里程碑 M5：变异测试、模型试做、反作弊审计与来源授权

- 目标：产出 `verifier/mutation_report.txt`（存活率 ≤ 30%）、`audit/model_trial_log.md`、`audit/anti_cheat_audit.md`、`SOURCES.md`，并通过 `verifier/check_sources.py`。
- 完成节点：N6、N7、N8。
- 检查点命令：`python3 milestones/check_milestone.py M5`
- 通过标准：变异报告 `result: PASS` 且存活率 ≤ 30%；审计两文件存在且字段完整；来源扫描 PASS。