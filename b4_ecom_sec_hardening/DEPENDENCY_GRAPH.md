# 交付物依赖图

```mermaid
graph TD
    TASK["TASK.md 任务说明"] --> WS["workspace/ 初始缺陷环境"]
    TASK --> VER["verifier/ 判分脚本"]

    WS --> V1["workspace/db/migrations/V1__schema.sql"]
    WS --> SEED["workspace/db/seed.sql"]
    WS --> APP["workspace/src/main/java/app"]
    WS --> TESTS["workspace/src/test/java 判分测试"]
    WS --> MIGRATE["workspace/scripts/migrate.sh"]
    WS --> COMPOSE["docker-compose.yml"]

    V1 --> MIGRATION["verifier/migration_check.sh"]
    SEED --> MIGRATION
    MIGRATE --> MIGRATION
    COMPOSE --> MIGRATION

    APP --> REF["reference_solution/ 修复代码"]
    V2["reference_solution/db/migrations/V2__fix.sql + down"] --> MIGRATION
    V2 --> REF

    TESTS --> CRIT2["verifier/criterion2_check.sh"]
    REF --> CRIT2
    CRIT2 --> RUN["verifier/run.sh"]
    MIGRATION --> RUN

    REF --> CONC["verifier/concurrency_check.sh"]
    CONC --> RUN

    TESTS --> MUT["verifier/mutation_runner.py"]
    REF --> MUT
    MUT --> REPORT["verifier/mutation_report.md"]
    REPORT --> RUN

    REF --> SCAN["verifier/secret_scan.py"]
    SCAN --> RUN
    RUN --> ACCEPT["verifier/test_delivery_acceptance.py"]

    ACCEPT --> MILESTONES["MILESTONES.md"]
    ACCEPT --> DEP["DEPENDENCY_GRAPH.md"]
    ACCEPT --> AUDIT["AUDIT.md"]
    ACCEPT --> SOURCES["SOURCES.md"]
    ACCEPT --> LICENSE["LICENSE.md"]
    AUDIT --> TRIAL["verifier/audit/model_trial*.patch/json"]
    SOURCES --> RUN
    LICENSE --> RUN
    MILESTONES --> RUN
    DEP --> RUN
```

## 依赖边说明

- `TASK.md` → `workspace/`、`verifier/`：任务说明约束初始环境与判分口径。
- `V1__schema.sql` + `seed.sql` + `migrate.sh` + `V2__fix*.sql` → `migration_check.sh`：空库 up/down/up 与种子升级闭环。
- `reference_solution/`（4 个 Java 文件 + V2 迁移）→ `criterion2_check.sh`、`concurrency_check.sh`、`mutation_runner.py`：参考解同时是判分通过对象、并发验证对象与变异源文件。
- `verifier/tests/` → 判分与变异：`verifier` 在判分前用 `tests/` 覆盖 `src/test/java`，防止提交方改测试。
- `mutation_runner.py` → `mutation_report.md` → `test_delivery_acceptance.py`：报告含参考解 SHA-256 指纹与 20 个变异体结果，验收自查校验指纹防止陈旧报告。
- `AUDIT.md` → `verifier/audit/*`：模型试做与反作弊审计的原始输入/输出/补丁/JSON 指标。
- `SOURCES.md`、`LICENSE.md` → 覆盖全部交付文件与第三方许可（Maven Wrapper）。
