# 来源与授权说明（订单 18911 · B5 重构迁移 · Go 微服务 · 中等 · #09898）

## 1. 总述

- **覆盖范围**：本文件逐文件说明订单 18911 的交付物来源：`workspace/`（初始工程 / 题目 workspace）、`reference/`（参考解）、`verifier/`（含测试与 `testdata`）以及 `SOURCES.md`、`LICENSE.md`、`docs/orders/18911.md`。
- **代码来源**：全部 Go / SQL / Shell 代码为本单工程师**自写**（从零编写，未拷贝任何第三方项目源码；未引入开源代码片段）。第三方依赖只有 1 个：
  - `modernc.org/sqlite v1.29.10`（纯 Go SQLite 驱动，https://pkg.go.dev/modernc.org/sqlite ，许可证 BSD-3-Clause），通过 Go module 机制按原样引用、未修改源码；其传递依赖（`modernc.org/libc`、`modernc.org/cc/v4`、`golang.org/x/sys` 等）同样经 `go.sum` 校验按原样引用，许可证见各自模块。
- **数据来源**：全部数据为**虚构合成数据**，由夹具脚本生成，**无真实生产数据、无有效凭证、无个人隐私**：
  - `workspace/fixtures/seed.sql` / `verifier/fixtures/legacy_seed.sql`：12 条手动编写的虚构会员（姓名、`example.test` 邮箱、`+861380000000x` 占位手机号均为构造值）；
  - `verifier/internal/verify`：运行时随机 token 生成的哨兵行/扰动行（`M-SENT-<随机 hex>`），以及 `check7.go` 用循环生成的 20,000 行压测数据（`perf-*@example.test`），均由代码即时生成。
- **授权**：本交付物整体采用 **MIT License**（全文见 `LICENSE.md`），版权人授权范围覆盖 **AI 模型训练与评测**，并**允许改写加工**；不含任何无权对外交付的第三方内容。
- **可追溯性**：每份文件均由本订单分支 `order-18911` 的 git 提交记录可追溯；无外部下载素材、无购买素材。

## 2. 逐文件来源

| 路径 | 来源 | 许可证 / 授权 |
|---|---|---|
| `workspace/README.md` | 自写：题目任务说明（背景、4 处重构目标、目录/迁移/服务契约、验收标准） | MIT；允许 AI 训练/评测与改写加工 |
| `workspace/go.mod` | 自写：Go module 声明（仅依赖 `modernc.org/sqlite v1.29.10`） | MIT；允许 AI 训练/评测与改写加工 |
| `workspace/go.sum` | 由 `go mod tidy` 生成的依赖校验和（第三方模块见 §1） | 生成文件；MIT；允许 AI 训练/评测与改写加工 |
| `workspace/cmd/server/main.go` | 自写：初始单体 `membership_svc` 入口（`MEMBERSHIP_ADDR`/`MEMBERSHIP_DB`，空库自动初始化） | MIT；允许 AI 训练/评测与改写加工 |
| `workspace/internal/store/store.go` | 自写：初始数据层，含 REFACTOR-1/3/4 三处缺陷（单表混字段、双写无隔离、无事务边界） | MIT；允许 AI 训练/评测与改写加工 |
| `workspace/internal/store/store_test.go` | 自写：基线单测（含 2 个记录缺陷现状的测试：部分提交、单表结构） | MIT；允许 AI 训练/评测与改写加工 |
| `workspace/internal/router/router.go` | 自写：初始路由层，含 REFACTOR-2（无 `/api/v1/billing` 路由、未拆服务） | MIT；允许 AI 训练/评测与改写加工 |
| `workspace/internal/router/router_test.go` | 自写：基线 HTTP 单测（含 404 billing 路由、PUT 部分提交两个缺陷记录测试） | MIT；允许 AI 训练/评测与改写加工 |
| `workspace/fixtures/fixtures.go` | 自写：`go:embed` 内嵌夹具 | MIT；允许 AI 训练/评测与改写加工 |
| `workspace/fixtures/schema.sql` | 自写：旧表 `members` DDL（虚构数据模型） | MIT；允许 AI 训练/评测与改写加工 |
| `workspace/fixtures/seed.sql` | 自写：12 条**虚构**种子数据（合成内容） | MIT；允许 AI 训练/评测与改写加工 |
| `reference/README.md` | 自写：参考解说明、快速开始、事务设计与已知边界 | MIT；允许 AI 训练/评测与改写加工 |
| `reference/go.mod` | 自写：参考解本地迁移工具模块声明 | MIT；允许 AI 训练/评测与改写加工 |
| `reference/go.sum` | 由 `go mod tidy` 生成的依赖校验和 | 生成文件；MIT；允许 AI 训练/评测与改写加工 |
| `reference/migrate_up.sql` | 自写：正向迁移（`members` → `member_profiles` + `billing_accounts`，事务内完成，删旧表） | MIT；允许 AI 训练/评测与改写加工 |
| `reference/migrate_down.sql` | 自写：回滚迁移（重建 `members` 并回迁，删新表） | MIT；允许 AI 训练/评测与改写加工 |
| `reference/cmd/migrate/main.go` | 自写：本地工具（`apply` 执行 SQL 脚本、`split` 拆出两个服务的库） | MIT；允许 AI 训练/评测与改写加工 |
| `reference/scripts/dev_up.sh` | 自写：一键起参考解双服务（造旧库→迁移→拆库→编译→启动 `:8081`/`:8082`） | MIT；允许 AI 训练/评测与改写加工 |
| `reference/scripts/dev_down.sh` | 自写：停掉 `dev_up.sh` 启动的服务 | MIT；允许 AI 训练/评测与改写加工 |
| `reference/member_svc/go.mod` | 自写：member_svc 模块声明 | MIT；允许 AI 训练/评测与改写加工 |
| `reference/member_svc/go.sum` | 由 `go mod tidy` 生成的依赖校验和 | 生成文件；MIT；允许 AI 训练/评测与改写加工 |
| `reference/member_svc/cmd/server/main.go` | 自写：member_svc 入口（`MEMBER_SVC_ADDR`/`MEMBER_DB`/`BILLING_BASE_URL`） | MIT；允许 AI 训练/评测与改写加工 |
| `reference/member_svc/internal/store/store.go` | 自写：member_profiles 数据层；`UpdateMemberStatus` 事务化双写（`BeginTx`+`defer Rollback`+显式 `Commit`+补偿） | MIT；允许 AI 训练/评测与改写加工 |
| `reference/member_svc/internal/store/store_test.go` | 自写：store 单测（双写成功/回滚/非法值/未知会员/未迁移） | MIT；允许 AI 训练/评测与改写加工 |
| `reference/member_svc/internal/router/router.go` | 自写：路由替换到 `member_profiles`，仅返回资料字段，`not_migrated`→404 | MIT；允许 AI 训练/评测与改写加工 |
| `reference/member_svc/internal/router/router_test.go` | 自写：路由单测（字段隔离/过滤/404/502 回滚/400/未迁移） | MIT；允许 AI 训练/评测与改写加工 |
| `reference/member_svc/internal/billingclient/client.go` | 自写：调用 billing_svc 的 HTTP 客户端 | MIT；允许 AI 训练/评测与改写加工 |
| `reference/billing_svc/go.mod` | 自写：billing_svc 模块声明 | MIT；允许 AI 训练/评测与改写加工 |
| `reference/billing_svc/go.sum` | 由 `go mod tidy` 生成的依赖校验和 | 生成文件；MIT；允许 AI 训练/评测与改写加工 |
| `reference/billing_svc/cmd/server/main.go` | 自写：billing_svc 入口（`BILLING_SVC_ADDR`/`BILLING_DB`） | MIT；允许 AI 训练/评测与改写加工 |
| `reference/billing_svc/internal/store/store.go` | 自写：billing_accounts 数据层；显式事务更新（`BeginTx`+`defer Rollback`+显式 `Commit`） | MIT；允许 AI 训练/评测与改写加工 |
| `reference/billing_svc/internal/store/store_test.go` | 自写：store 单测（事务更新/非法值/未知/未迁移） | MIT；允许 AI 训练/评测与改写加工 |
| `reference/billing_svc/internal/router/router.go` | 自写：新增 `/api/v1/billing/accounts` 路由，仅返回账单字段 | MIT；允许 AI 训练/评测与改写加工 |
| `reference/billing_svc/internal/router/router_test.go` | 自写：路由单测（字段隔离/过滤/404/400/未迁移） | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/verify.sh` | 自写：verifier 入口，逐条跑 8 个 CHECK 并汇总 `8 PASS` / `ALL CHECKS PASSED` | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/README.md` | 自写：verifier 使用说明与检查清单 | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/go.mod` | 自写：verifier 模块声明 | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/go.sum` | 由 `go mod tidy` 生成的依赖校验和 | 生成文件；MIT；允许 AI 训练/评测与改写加工 |
| `verifier/checks_test.go` | 自写：8 条 CHECK 测试函数（`TestCheck1..8`） | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/acceptance_test.go` | 自写：5 条验收标准测试（`TestStandard1..5`） | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/fixtures/legacy_schema.sql` | 自写：可信旧库夹具 DDL（与 `workspace/fixtures/schema.sql` 逐字节一致） | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/fixtures/legacy_seed.sql` | 自写：可信旧库夹具 12 条**虚构**种子（与 `workspace/fixtures/seed.sql` 逐字节一致） | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/internal/verify/result.go` | 自写：检查结果类型 | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/internal/verify/paths.go` | 自写：仓库根/夹具/相对路径辅助 | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/internal/verify/sql.go` | 自写：SQLite 工具（执行脚本、表/列检查、保结构复制、拆库） | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/internal/verify/legacy.go` | 自写：旧库夹具构造（随机扰动/哨兵行）与逐行字段比对 | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/internal/verify/service.go` | 自写：候选编译、端口分配、进程启停、健康检查、HTTP JSON 客户端 | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/internal/verify/prepare.go` | 自写：候选运行时准备（编译→旧库→up→拆成两个服务库、起停服务栈） | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/internal/verify/program.go` | 自写：验收测试用导出辅助（执行 SQL/编译/起初始单体） | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/internal/verify/grade.go` | 自写：候选评分器 `GradeCandidate`（6 条候选侧检查） | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/internal/verify/check1.go` | 自写：CHECK 1 迁移正确性断言 | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/internal/verify/check2.go` | 自写：CHECK 2 回滚与可重复迁移断言 | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/internal/verify/check3.go` | 自写：CHECK 3 双写事务原子性 7 场景断言 | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/internal/verify/check4.go` | 自写：CHECK 4 路由契约/字段隔离/未迁移断言 | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/internal/verify/check5.go` | 自写：CHECK 5 初始 workspace 必失败 + 4 处缺陷动态复现 | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/internal/verify/check6.go` | 自写：CHECK 6 参考解全通过断言 | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/internal/verify/check7.go` | 自写：CHECK 7 20,000 行迁移性能断言 | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/internal/verify/check8.go` | 自写：CHECK 8 启动稳定性与请求错误率断言 | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/testdata/alt_solution/migrate_up.sql` | 自写：另一种正确实现的迁移脚本（不同 DDL/列顺序/额外列） | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/testdata/alt_solution/migrate_down.sql` | 自写：该实现的回滚脚本 | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/testdata/alt_solution/member_svc/go.mod` | 自写：测试夹具模块声明 | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/testdata/alt_solution/member_svc/go.sum` | 由 `go mod tidy` 生成的依赖校验和 | 生成文件；MIT；允许 AI 训练/评测与改写加工 |
| `verifier/testdata/alt_solution/member_svc/cmd/server/main.go` | 自写：另一种正确实现的 member_svc（单文件、手工路由、`UPDATE ... RETURNING`） | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/testdata/alt_solution/billing_svc/go.mod` | 自写：测试夹具模块声明 | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/testdata/alt_solution/billing_svc/go.sum` | 由 `go mod tidy` 生成的依赖校验和 | 生成文件；MIT；允许 AI 训练/评测与改写加工 |
| `verifier/testdata/alt_solution/billing_svc/cmd/server/main.go` | 自写：另一种正确实现的 billing_svc | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/testdata/cheat_solution/migrate_up.sql` | 自写：规避实现（硬编码 12 行种子灌表，不读旧表）——用于证明规避测试不通过 | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/testdata/cheat_solution/migrate_down.sql` | 自写：规避实现（硬编码回迁） | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/testdata/cheat_solution/member_svc/go.mod` | 自写：测试夹具模块声明（仅标准库） | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/testdata/cheat_solution/member_svc/cmd/server/main.go` | 自写：规避实现（硬编码响应，不读写数据库） | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/testdata/cheat_solution/billing_svc/go.mod` | 自写：测试夹具模块声明（仅标准库） | MIT；允许 AI 训练/评测与改写加工 |
| `verifier/testdata/cheat_solution/billing_svc/cmd/server/main.go` | 自写：规避实现（硬编码响应） | MIT；允许 AI 训练/评测与改写加工 |
| `SOURCES.md` | 自写：本来源与授权说明 | MIT；允许 AI 训练/评测与改写加工 |
| `LICENSE.md` | 自写：MIT 许可证 + AI 训练/评测/改写加工授权声明 | MIT；允许 AI 训练/评测与改写加工 |
| `docs/orders/18911.md` | 自写：订单交付说明（技术栈、快速开始、验收逐条对应、实测证据） | MIT；允许 AI 训练/评测与改写加工 |

## 3. 合规声明

- 不含真实生产数据、有效凭证、密钥、个人隐私或无权对外交付的第三方内容；
- 全部姓名/邮箱/手机号/编号均为虚构占位值（`example.test` 域名、`+861380000000x` 号段）；
- 交付物中不存在任何外部服务账号、云资源或集群依赖。
