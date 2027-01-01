# verifier（订单 18911 · Go 微服务·重构迁移）

verifier 是本题的独立评测器：黑盒断言「表结构 / 数据 / HTTP 契约 / 事务结果 / 性能 / 稳定性」，不依赖候选内部包名或代码结构；对任何满足 `workspace/README.md` 契约的实现都应通过，对不完整或规避实现必须失败。

## 用法

```bash
cd verifier
bash verify.sh
```

- 依次跑 8 个 CHECK（每个 CHECK 是 `checks_test.go` 里一个独立 Go test 函数，独立进程 + 300s 超时）；
- 全部 PASS 时最后输出 `8 PASS, 0 FAIL, 0 TIMEOUT` 与 `ALL CHECKS PASSED`，退出码 0；否则退出码 1。
- 依赖：Go 1.22+ 在 `PATH`；模块依赖 `modernc.org/sqlite v1.29.10`（`go.sum` 锁定）。
- HTTP 断言用 Go `net/http`（不依赖 `curl`）；SQLite 断言用纯 Go 驱动（不依赖 `sqlite3` CLI）。

也可以单独跑全部 Go 测试（含验收标准测试 `TestStandard1..5` + `TestCheck1..8`）：

```bash
cd verifier && go test -v -count=1 ./...
```

## 8 条检查

| # | Go test | 断言内容 |
|---|---|---|
| 1 | `TestCheck1_MigrateUp` | 可信夹具造旧库（+随机扰动/哨兵行）→ 执行 `migrate_up.sql` → 两新表存在且必填列齐、旧表 `members` 删除、逐行逐字段一致、`member_id` 唯一且无孤儿、`integrity_check=ok`、哨兵行可见 |
| 2 | `TestCheck2_MigrateDown` | 迁移后执行 `migrate_down.sql` → `members` 回来且逐字段与迁移前一致、两新表删除、`up→down→up` 可重复 |
| 3 | `TestCheck3_TransactionAtomicity` | 7 个场景：双写成功；billing 不可达；billing 返回 500（stub）；非法 `billing_status`；非法 `status`；未知会员；仅改 `status`。失败场景验证两库均无部分提交 |
| 4 | `TestCheck4_Routing` | 两个服务的 `/healthz`、列表/过滤/单条/404、资料与账单字段互不混入、与旧库逐行一致、随机哨兵行通过 API 可见、未迁移库一律 `404 not_migrated` |
| 5 | `TestCheck5_WorkspaceFails` | 初始 `workspace/` 必须被评分器判失败，且 4 处缺陷动态复现（单表混字段 / 无 billing 路由 / 非法值 PUT 后部分提交） |
| 6 | `TestCheck6_ReferencePasses` | `reference/`（根、member_svc、billing_svc）三个模块 `go test ./...` 通过 + 候选评分器（CHECK 1/2/3/4/7/8）6/6 PASS |
| 7 | `TestCheck7_MigrationPerf` | 20,000 行旧库 × 5 轮全新空库迁移，中位耗时 ≤ 5 秒，每轮行数/金额和/id 和校验一致 |
| 8 | `TestCheck8_ServiceStability` | 3 轮全新库+全新端口启动（`/healthz` ≤ 5s、SIGTERM 干净退出）；4 并发 × 100 混合请求首轮 5xx ≤ 5%，重试 3 次内零失败 |

## 候选评分器

`internal/verify.GradeCandidate` 对任意候选目录执行 6 条候选侧检查（CHECK 1/2/3/4/7/8），候选目录约定见 `workspace/README.md` §3：

```
<candidate>/migrate_up.sql
<candidate>/migrate_down.sql
<candidate>/member_svc/{go.mod,cmd/server/...}
<candidate>/billing_svc/{go.mod,cmd/server/...}
```

`verify` 会编译候选两个服务（`go build -o <tmp> ./cmd/server`），用自己维护的可信夹具 `fixtures/legacy_schema.sql` + `fixtures/legacy_seed.sql` 造旧库（叠加随机 token 扰动），再把迁移结果拆成 `member.db`（仅 `member_profiles`）与 `billing.db`（仅 `billing_accounts`）分别喂给两个服务——因此服务不能假设另一张表在同一个库里。

## 验收标准测试（`acceptance_test.go`）

| 测试 | 对应验收标准 |
|---|---|
| `TestStandard1_DeliverablesComplete` | 标准 1：任务说明、初始 workspace、参考解、verifier 四类工件齐全且可编译/自测通过 |
| `TestStandard2_EnvironmentStartsAndReproduces` | 标准 2：无外部依赖、初始单体两次全新启动响应一致、参考解 3 轮启动稳定、两次独立迁移逐字段一致 |
| `TestStandard3_VerifierCoversFunctionalRegressionAndPerf` | 标准 3：verify.sh 覆盖 8 条 CHECK，功能/回归/事务/正确性/性能独立复核 PASS |
| `TestStandard4_IncompleteAndCheatFailCorrectAlternativePass` | 标准 4：workspace、缺 DROP TABLE 变体、`testdata/cheat_solution` 均 FAIL；`testdata/alt_solution`（不同 DDL/列顺序/代码结构）6/6 PASS |
| `TestStandard5_SourcesAndLicense` | 标准 5：`SOURCES.md` 覆盖全部交付文件、`LICENSE.md` 为 MIT 且允许 AI 训练/评测/改写加工、无真实凭证模式 |

## 目录

```
verifier/
  verify.sh                 入口（8 条 CHECK）
  checks_test.go            TestCheck1..8
  acceptance_test.go        TestStandard1..5
  internal/verify/          全部断言逻辑（DB/HTTP/进程/构建/性能）
  fixtures/                 可信旧库夹具（legacy_schema.sql / legacy_seed.sql）
  testdata/alt_solution/    另一种正确实现（不同 DDL/列顺序/单文件服务）
  testdata/cheat_solution/  规避实现（硬编码种子灌表 + 硬编码响应）——必须 FAIL
```
