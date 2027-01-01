# 参考解（reference）：`membership_svc` → `member_svc` + `billing_svc`

参考解是本题的一份完整、可独立运行的双服务实现，与 `workspace/` 初始单体并存、互不依赖（仅在本地起服务脚本里读取 `workspace/fixtures/` 的旧库夹具）。

## 目录

| 路径 | 内容 |
|---|---|
| `migrate_up.sql` | 旧库 `members` → `member_profiles` + `billing_accounts`，`DROP TABLE members`，全程 `BEGIN IMMEDIATE … COMMIT` |
| `migrate_down.sql` | 回滚：重建 `members` 并回迁整行（`LEFT JOIN`），删除两张新表 |
| `member_svc/` | 会员资料服务（独立 Go module）。`internal/store/store.go` 事务化双写；`internal/router/router.go` 路由替换；`internal/billingclient/client.go` 调 billing_svc |
| `billing_svc/` | 账单服务（独立 Go module）。`internal/store/store.go` 显式事务；`internal/router/router.go` 新增 `/api/v1/billing/accounts` 路由 |
| `cmd/migrate/` | 本地工具：`apply -db -sql` 执行 SQL 脚本；`split -src -member -billing` 把迁移后单库拆成两个服务的库 |
| `scripts/dev_up.sh` / `dev_down.sh` | 一键：造旧库 → up → split → 编译启动 `:8081` / `:8082` |

## 快速开始（本地手动复核）

```bash
cd reference
bash scripts/dev_up.sh          # 默认 member_svc :8081、billing_svc :8082（MEMBER_PORT / BILLING_PORT 可覆盖）
curl -s http://127.0.0.1:8081/healthz
curl -s http://127.0.0.1:8081/api/v1/members/1
curl -s http://127.0.0.1:8082/api/v1/billing/accounts/1
curl -s -X PUT http://127.0.0.1:8081/api/v1/members/1/status \
     -H 'Content-Type: application/json' -d '{"status":"suspended","billing_status":"delinquent"}'
bash scripts/dev_down.sh
```

## 环境变量

| 服务 | 变量 | 默认 |
|---|---|---|
| member_svc | `MEMBER_SVC_ADDR` | `:8081` |
| member_svc | `MEMBER_DB` | `data/member.db`（只含 `member_profiles`） |
| member_svc | `BILLING_BASE_URL` | `http://127.0.0.1:8082` |
| billing_svc | `BILLING_SVC_ADDR` | `:8082` |
| billing_svc | `BILLING_DB` | `data/billing.db`（只含 `billing_accounts`） |

## 单元测试

```bash
cd reference/member_svc  && go test ./...
cd reference/billing_svc && go test ./...
cd reference             && go test ./...   # cmd/migrate 无测试，编译通过即可
```

测试覆盖：

- `member_svc/internal/store`：双写成功、billing 写入失败回滚、billing 预读失败不落库、非法 status / billing_status 不触碰任何存储、未知会员不调用 billing、未迁移 `ErrNotMigrated`、列表过滤；
- `member_svc/internal/router`：`/healthz`、列表只含资料字段、过滤、单条、404、PUT 成功、billing 失败 502 且本地回滚、非法值 400 且不调 billing、未迁移 404 `not_migrated`；
- `billing_svc/internal/store`：事务更新、非法值不改行、未知 404、未迁移 `ErrNotMigrated`；
- `billing_svc/internal/router`：列表/单条/更新/400/404/未迁移 404。

## 事务设计（REFACTOR-3 / REFACTOR-4）

`member_svc/internal/store.UpdateMemberStatus`：

1. 入参校验（`status`、`billing_status`）——非法直接 `400 invalid_input`，不碰任何存储；
2. `BeginTx` + `defer tx.Rollback()`；事务内 `UPDATE member_profiles SET status=?, updated_at=? WHERE id=?`（0 行 ⇒ `404 not_found`，不调 billing）；
3. `billing_status` 非空时：先 `GET /api/v1/billing/accounts/{id}` 记录旧值（补偿用），再 `PUT /api/v1/billing/accounts/{id}/status`；任一步失败 ⇒ 返回 `ErrBilling`（`502 billing_failed`），`defer` 触发本地 ROLLBACK ⇒ 本地库无部分提交；
4. 两端都成功后 `tx.Commit()`；若 COMMIT 本身失败（极小概率），best-effort 把 billing 状态补偿回旧值（`context.WithoutCancel`）。

`billing_svc/internal/store.UpdateAccountStatus`：`BeginTx` → `UPDATE billing_accounts` → 事务内 `SELECT` 读回 → 显式 `Commit`，`defer tx.Rollback()` 兜底。

已知边界（诚实说明）：跨服务双写不是 2PC/outbox —— 「billing 已提交、本地 COMMIT 失败」窗口用补偿写收敛（best-effort），极端情况下仍可能短暂不一致；生产化应改为 outbox + 幂等重放。本题的可观察断言（任一步失败两库无部分提交）已由 verifier CHECK 3 的 7 个场景覆盖。
