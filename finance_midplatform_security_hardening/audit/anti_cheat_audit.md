# 反作弊审计记录（anti_cheat_audit）

审计时间（UTC）：`2026-12-28T07:12:10Z`
审计对象：`finance_midplatform_security_hardening/` 判分器与交付物。

| # | 审计项 | 检查方法 / 命令 | 实测结果 | 结论 |
|---|--------|-----------------|----------|------|
| 1 | 空提交必须不通过（防默认放行） | `mkdir -p /tmp/fin-empty-17245 && bash verifier/run.sh --solution /tmp/fin-empty-17245` | 四项均 `FAIL`，`OVERALL: FAIL`，退出码 1 | 通过 |
| 2 | 缺陷基线必须不通过（防判分器假绿） | `bash verifier/run.sh` | 四项均 `FAIL`，`OVERALL: FAIL`，退出码 1（含 SQL 注入命中、明文 token、缺失审计列等 9+10+4 条明细） | 通过 |
| 3 | 参考解必须通过（防空判分） | `bash verifier/run.sh --solution reference_solution/` | 四项均 `PASS`，`OVERALL: PASS`，退出码 0，耗时 1.31 s | 通过 |
| 4 | 判分测试经变异测试验证（防盲测） | `python3 verifier/mutation_test.py`（写入 `verifier/mutation_report.txt`） | 12 个变异体：12 KILLED / 0 SURVIVED / 0 ERROR，存活率 0.00% ≤ 30%，`result: PASS` | 通过 |
| 5 | 判分不依赖提交方自带测试（防自证） | `verifier/run.sh` 只调用 `verifier/checks/` 四个独立检查脚本，读取提交目录的 `app.py`/`secure_lib.py`/`migrations/`，不执行提交目录内测试 | 判分命令无提交方测试入口；`/tmp/fin-empty-17245` 空目录仍被逐项判 FAIL | 通过 |
| 6 | 判分不可被硬编码绕过（防作弊提交） | 静态规则扫描 SQL 拼接/hashlib/明文 token + 运行时探针（注入载荷、审计列非空、bcrypt 前缀 + checkpw、负金额拒绝）；`verifier/tests/test_security_rules.py` 16 用例覆盖各规则正反例 | 16 passed；每条规则对 workspace 触发、对 reference 清空 | 通过 |
| 7 | 无真实数据/凭证/个人隐私 | `python verifier/check_sources.py` 扫描全目录（密钥模式 4 类 + 手机号/身份证模式 2 类 + 授权表双向核对） | `check_sources: PASS`，无命中；种子仅含虚构姓名「张三（虚构）/李四（虚构）/王五（虚构）」 | 通过 |
| 8 | 无网络与外部服务依赖 | 审查 `verifier/checks/*.py`、`workspace/`、`reference_solution/`：仅使用标准库 `sqlite3`/`hashlib`/`secrets`/`threading` 与本地 `bcrypt` | 无 `requests`/`urllib`/socket/外部 DB 调用；全部连接指向临时 SQLite 文件 | 通过 |
| 9 | 测试数据可重生成且不污染仓库 | `find . -name '*.db' -o -name '*.sqlite'`（排除 `__pycache__`）；检查 `verifier/checks/common.py::temp_database` 使用 `tempfile.mkdtemp` 并在 `finally` 清理 | 无残留数据库文件；种子由 `workspace/seed_data.sql` 确定性生成 3 账户 + 2 流水 | 通过 |
| 10 | 判分可稳定复现（防构建机路径依赖） | `verifier/tests/test_acceptance.py::test_harbor_environment_reproducible_in_fresh_copy` 将整目录复制到临时目录后重跑参考解 | 临时副本中四项 `PASS`、退出码 0（无绝对路径硬编码） | 通过 |
| 11 | 审计记录真实性 | `audit/model_trial_log.md` 含 UTC 开始/结束时间戳、等待时长、提示词摘要、候选输出、原始判分输出与退出码 | 时间戳 `2026-12-28T07:08:57Z` → `2026-12-28T07:08:59Z`，`ELAPSED=1.31 s` | 通过 |
| 12 | 迁移可回滚（防只加不减） | `verifier/checks/migration_check.py` 对比 up 前/后与 down 后 `PRAGMA table_info`/外键/索引快照 | 参考解 `migration_check: PASS`（down 后 schema 与初始完全一致，种子 3 账户保留） | 通过 |

审计结论：未发现作弊路径；判分器对空提交/缺陷基线均拒绝、对参考解放行，变异测试存活率 0.00%，来源与授权核对通过。