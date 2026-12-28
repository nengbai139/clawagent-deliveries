# 里程碑拆解、检查点与时间记录

本任务共 5 个里程碑；每个检查点命令都可以在仓库根目录直接复跑（需 JDK 17+、Maven 3.9+、PostgreSQL 15+；无 Docker daemon 时 `verifier/lib.sh` 会自动回退到本机 PostgreSQL 临时实例）。

| 里程碑 | 产出 | 检查点命令 | 预期输出（实测见 `docs/orders/17191.md`） | 实测耗时 |
|---|---|---|---|---|
| M1 环境与初始缺陷 | `workspace/`（Spring Boot 3.2.12、V1 schema、seed、4 处缺陷） | `bash b4_ecom_sec_hardening/verifier/migration_check.sh`（V1 空库 + seed 3 行） | `MIGRATION_UP_DOWN_OK`，`SEED_ORDERS_ON_V1=3` | 约 4s |
| M2 参考解与判分双跑 | `reference_solution/`（4 个修复文件 + `V2__fix.sql`/down） | `bash b4_ecom_sec_hardening/verifier/criterion2_check.sh` | `Tests run: 16, Failures: 0, Errors: 0`；`REFERENCE_SOLUTION_RESULT=PASS`；`BUILD_FAIL_OR_TEST_FAIL`（空提交 `Failures: 10`） | 约 22s |
| M3 并发安全 | `InventoryTx` 行锁 + 乐观锁 | `bash b4_ecom_sec_hardening/verifier/concurrency_check.sh` | `CONCURRENCY_SUCCESS=500`、`CONCURRENCY_TOTAL_ERROR=0`、`CONCURRENCY_FINAL_STOCK=0`、`CONCURRENCY_FINAL_VERSION=500` | 约 8s |
| M4 变异测试 | `verifier/mutation_report.md` | `python3 b4_ecom_sec_hardening/verifier/mutation_runner.py` | `MUTATION_TOTAL=20`、`MUTATION_KILLED=20`、`MUTATION_KILL_RATE=100.0%`、`MUTATION_KILL_RATE>=90%` | 约 80s |
| M5 审计、来源与交付自查 | `AUDIT.md`、`SOURCES.md`、`LICENSE.md`、`verifier/audit/` | `python3 b4_ecom_sec_hardening/verifier/secret_scan.py && python3 -m unittest -v b4_ecom_sec_hardening/verifier/test_delivery_acceptance.py` | `HARDCODE_SCAN_VIOLATIONS=0`、`HARDCODE_SCAN_OK`、`OK` | 约 25s |

## 时间戳与等待时长（实测记录，UTC+8）

- 2026-12-28 01:32Z 环境检查：JDK 21.0.7、Maven 3.9.9（下载到本地工具目录）、PostgreSQL 16.16（本机临时实例，`docker-compose.yml` 固定 `postgres:15`）、Python 3.12.3。
- 2026-12-28 01:37Z 参考解首次全量测试：`Time elapsed` 各测试类 3.604s / 1.568s / 0.153s / 0.168s，总耗时 01:16 min（含 Maven 依赖首次下载）。
- 2026-12-28 01:38Z–01:41Z `verifier/run.sh` 分段实跑：参考解通过、空提交 10 failures、迁移闭环、并发误差 0。
- 2026-12-28 01:42Z 模型试做 1：墙钟 `ELAPSED_SECONDS=35.86`。
- 2026-12-28 01:43Z 模型试做 2：`duration_ms=37106`、`duration_api_ms=25844`、`num_turns=11`、`input_tokens=30375`、`cache_read_input_tokens=211200`、`output_tokens=7091`（含 `thinking_tokens=2501`）、`total_cost_usd=0.43475`。
- 2026-12-28 01:44Z 变异测试复跑：20/20 killed，杀死率 100.0%。
