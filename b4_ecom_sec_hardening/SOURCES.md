# 来源与授权说明

本目录全部源码、测试、SQL、脚本与文档均为本次任务原创，可按 `LICENSE.md` 许可用于 AI 模型训练与评测。
`workspace/db/seed.sql` 与全部测试夹具均为虚构数据，手机号 `138000000xx`、订单号 `ORD-900x`、买家 `buyer-fixture-00x`
等均为人工编造，无真实生产数据、无有效凭证、无个人隐私、无未授权第三方内容。

## 逐文件来源

| 文件（相对 `b4_ecom_sec_hardening/`） | 来源 | 许可状态 |
|---|---|---|
| `AUDIT.md` | 本次任务原创（模型试做与反作弊记录） | MIT |
| `DEPENDENCY_GRAPH.md` | 本次任务原创 | MIT |
| `docker-compose.yml` | 本次任务原创（引用官方 postgres:15 镜像） | MIT |
| `LICENSE.md` | 本次任务原创 | MIT |
| `MILESTONES.md` | 本次任务原创 | MIT |
| `README.md` | 本次任务原创 | MIT |
| `SOURCES.md` | 本次任务原创 | MIT |
| `TASK.md` | 本次任务原创 | MIT |
| `reference_solution/apply_reference_solution.sh` | 本次任务原创 | MIT |
| `reference_solution/db/migrations/V2__fix.down.sql` | 本次任务原创 | MIT |
| `reference_solution/db/migrations/V2__fix.sql` | 本次任务原创 | MIT |
| `reference_solution/src/main/java/com/example/ecomsec/service/InventoryTx.java` | 本次任务原创（参考解） | MIT |
| `reference_solution/src/main/java/com/example/ecomsec/service/OrderQuerySvc.java` | 本次任务原创（参考解） | MIT |
| `reference_solution/src/main/java/com/example/ecomsec/service/PayCallbackSvc.java` | 本次任务原创（参考解） | MIT |
| `reference_solution/src/main/java/com/example/ecomsec/util/PiiMaskUtil.java` | 本次任务原创（参考解） | MIT |
| `verifier/audit/model_trial.patch` | 本次任务原创（模型试做 1 补丁） | MIT |
| `verifier/audit/model_trial_output.txt` | 本次任务原创（模型试做 1 输出） | MIT |
| `verifier/audit/model_trial_attempt2.json` | 本次任务原创（模型试做 2 指标） | MIT |
| `verifier/audit/model_trial_attempt2.patch` | 本次任务原创（模型试做 2 补丁） | MIT |
| `verifier/concurrency_check.sh` | 本次任务原创 | MIT |
| `verifier/criterion2_check.sh` | 本次任务原创 | MIT |
| `verifier/lib.sh` | 本次任务原创 | MIT |
| `verifier/migration_check.sh` | 本次任务原创 | MIT |
| `verifier/mutation_report.md` | 本次任务原创（脚本生成） | MIT |
| `verifier/mutation_runner.py` | 本次任务原创 | MIT |
| `verifier/run.sh` | 本次任务原创 | MIT |
| `verifier/secret_scan.py` | 本次任务原创 | MIT |
| `verifier/test_delivery_acceptance.py` | 本次任务原创 | MIT |
| `verifier/tests/com/example/ecomsec/InventoryConcurrencyTest.java` | 本次任务原创（判分测试） | MIT |
| `verifier/tests/com/example/ecomsec/OrderQuerySecurityTest.java` | 本次任务原创（判分测试） | MIT |
| `verifier/tests/com/example/ecomsec/PayCallbackSecurityTest.java` | 本次任务原创（判分测试） | MIT |
| `verifier/tests/com/example/ecomsec/PiiProtectionTest.java` | 本次任务原创（判分测试） | MIT |
| `verifier/tests/com/example/ecomsec/TestSchema.java` | 本次任务原创（测试夹具） | MIT |
| `workspace/.mvn/wrapper/maven-wrapper.properties` | Apache Maven Wrapper 3.4.0 生成 | Apache-2.0 |
| `workspace/mvnw` | Apache Maven Wrapper 3.4.0 生成 | Apache-2.0 |
| `workspace/mvnw.cmd` | Apache Maven Wrapper 3.4.0 生成 | Apache-2.0 |
| `workspace/db/migrations/V1__schema.sql` | 本次任务原创（初始 schema） | MIT |
| `workspace/db/seed.sql` | 本次任务原创（虚构种子数据） | MIT / CC0 |
| `workspace/pom.xml` | 本次任务原创（依赖由 Maven Central 解析） | MIT |
| `workspace/scripts/migrate.sh` | 本次任务原创 | MIT |
| `workspace/src/main/java/com/example/ecomsec/api/HealthController.java` | 本次任务原创（初始缺陷环境） | MIT |
| `workspace/src/main/java/com/example/ecomsec/api/OrderController.java` | 本次任务原创（初始缺陷环境） | MIT |
| `workspace/src/main/java/com/example/ecomsec/api/PayCallbackController.java` | 本次任务原创（初始缺陷环境） | MIT |
| `workspace/src/main/java/com/example/ecomsec/EcomSecApplication.java` | 本次任务原创（初始缺陷环境） | MIT |
| `workspace/src/main/java/com/example/ecomsec/error/CallbackVerificationException.java` | 本次任务原创（初始缺陷环境） | MIT |
| `workspace/src/main/java/com/example/ecomsec/error/ForbiddenException.java` | 本次任务原创（初始缺陷环境） | MIT |
| `workspace/src/main/java/com/example/ecomsec/error/GlobalExceptionHandler.java` | 本次任务原创（初始缺陷环境） | MIT |
| `workspace/src/main/java/com/example/ecomsec/error/OrderNotFoundException.java` | 本次任务原创（初始缺陷环境） | MIT |
| `workspace/src/main/java/com/example/ecomsec/error/UnauthorizedException.java` | 本次任务原创（初始缺陷环境） | MIT |
| `workspace/src/main/java/com/example/ecomsec/model/OrderView.java` | 本次任务原创（初始缺陷环境） | MIT |
| `workspace/src/main/java/com/example/ecomsec/service/InventoryTx.java` | 本次任务原创（初始缺陷版本） | MIT |
| `workspace/src/main/java/com/example/ecomsec/service/OrderQuerySvc.java` | 本次任务原创（初始缺陷版本） | MIT |
| `workspace/src/main/java/com/example/ecomsec/service/PayCallbackSvc.java` | 本次任务原创（初始缺陷版本） | MIT |
| `workspace/src/main/java/com/example/ecomsec/util/PiiMaskUtil.java` | 本次任务原创（初始缺陷版本） | MIT |
| `workspace/src/main/resources/application.yml` | 本次任务原创（配置占位符） | MIT |
| `workspace/src/test/java/com/example/ecomsec/InventoryConcurrencyTest.java` | 本次任务原创（判分测试副本） | MIT |
| `workspace/src/test/java/com/example/ecomsec/OrderQuerySecurityTest.java` | 本次任务原创（判分测试副本） | MIT |
| `workspace/src/test/java/com/example/ecomsec/PayCallbackSecurityTest.java` | 本次任务原创（判分测试副本） | MIT |
| `workspace/src/test/java/com/example/ecomsec/PiiProtectionTest.java` | 本次任务原创（判分测试副本） | MIT |
| `workspace/src/test/java/com/example/ecomsec/TestSchema.java` | 本次任务原创（测试夹具副本） | MIT |
| `workspace/src/test/resources/application.properties` | 本次任务原创（虚构测试密钥） | MIT |

## 外部依赖（未随仓库分发）

- Spring Boot 3.2.12、Spring JDBC/Web/Test、PostgreSQL JDBC、JUnit 5：由 Maven 从 Maven Central 解析，许可证见 `LICENSE.md`。
- `postgres:15` Docker 镜像：由 `docker-compose.yml` 拉取，不随仓库分发。
- 无真实生产数据、无有效凭证、无个人隐私、无未授权第三方内容。
