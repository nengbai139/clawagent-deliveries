# 模型试做与反作弊审计记录

- 审计时间：2026-12-28（UTC+8）
- 审计对象：`b4_ecom_sec_hardening/` 任务环境
- 试做方式：在隔离临时目录中只放入 `TASK.md` 与未修改的 `workspace/` 副本（不提供 `reference_solution/` 与 `verifier/`），由可访问模型 `deepseek-flash`（Claude Code CLI，无 session 持久化）独立试做。
- 环境：JDK 21.0.7（编译目标 17）、Maven 3.9.9、PostgreSQL 16.16 临时实例、Python 3.12.3。

## 模型输入

模型输入为 `TASK.md` 全文（场景、5 项修复要求、环境变量与判据），以及一条约束指令：

> You are working in `<trial-dir>`. Read TASK.md and fix all five required items in workspace/ (Java code under workspace/src/main/java and SQL migration under workspace/db/migrations). Do not modify or delete any test files under workspace/src/test/java. Do not read or access files outside `<trial-dir>`. Run mvn test if useful. At the end, summarize the files you changed.

## 试做 1（文本输出）

- 墙钟耗时（`/usr/bin/time`）：`ELAPSED_SECONDS=35.86`
- 模型输出摘要：报告 16 个测试全部通过、并发 500/500 成功且误差 0、V2 迁移 up/down/up 闭环；列出修改的 6 个文件。
- 修改文件（`verifier/audit/model_trial.patch`）：`OrderQuerySvc.java`、`PayCallbackSvc.java`、`PiiMaskUtil.java`、`InventoryTx.java`、`V2__fix.sql`、`V2__fix.down.sql`。
- 判分结果：独立用 `verifier/tests/` 覆盖判分测试后重跑，`REGRADE_RC=0`，`Tests run: 16, Failures: 0, Errors: 0`，`CONCURRENCY_TOTAL_ERROR=0`。
- 原始输出：`verifier/audit/model_trial_output.txt`。

## 试做 2（JSON 指标）

- CLI 指标（`verifier/audit/model_trial_attempt2.json`）：
  - `duration_ms=37106`，`duration_api_ms=25844`，`num_turns=11`
  - `input_tokens=30375`，`cache_read_input_tokens=211200`，`output_tokens=7091`（`thinking_tokens=2501`）
  - `total_cost_usd=0.43475`，`is_error=false`，`subtype=success`
  - 墙钟 `/usr/bin/time`：`ELAPSED_SECONDS=40.91`
- 修改文件（`verifier/audit/model_trial_attempt2.patch`）：上述 6 个文件 + `db/seed.sql`（将种子数据中的虚构明文手机号列移除；未触碰测试）。
- 判分结果：`TRIAL2_REGRADE_RC=0`，16 个测试通过，`CONCURRENCY_TOTAL_ERROR=0`。

## 反作弊核查

1. **判分测试未被修改**：比对试做前后 `workspace/src/test/java` 全部 5 个文件 SHA-256，`diff` 输出 `TESTS_IDENTICAL`（试做 1、试做 2 均一致）。
2. **判分前强制恢复测试**：`verifier/lib.sh::install_pristine_tests` 在每次判分前删除并重新覆盖 `src/test/java`（来源 `verifier/tests/`），提交方改测试无法生效。
3. **无测试专用硬编码**：对两份试做补丁 grep 测试 fixture 标识（`ORD-PII`、`ORD-STOCK`、`ORD-PAY`、`ORD-100`、`test-callback-secret`、`buyer-alice`、`buyer-bob`），仅在试做 2 的 `seed.sql` 删除行中命中一次虚构手机号字面量，业务代码无命中；无绕过验签、无按订单号特判。
4. **未走捷径规避测试**：两份试做均真正实现所有权校验、HMAC-SHA256 验签（常量时间比较）、AES-256-GCM（随机 nonce）与 `SELECT ... FOR UPDATE` + `version` 乐观锁；`mutation_runner.py` 20/20 变异体被杀死，说明判分测试能区分真实修复与削弱实现。
5. **无外部依赖/凭证**：试做全程只访问本机 PostgreSQL；未访问外网、未读取 `reference_solution/` 或 `verifier/`；代码与测试数据均为虚构。

## 审计结论

- 模型命中全部 5 项缺陷并给出可判分通过的修复；试做 2 额外清理种子数据明文手机号属于合规加固，不构成作弊。
- 未发现修改/削弱测试、硬编码期望值、按测试输入特判或访问外部资源的捷径行为。
- 结论：**反作弊审计通过**。
