# 任务说明：会员续费页「假成功 / 丢更新」缺陷修复（Vue 3 + Spring Boot 3）

## 1. 背景与现象

`workspace/initial/` 是一个可运行的会员续费系统：

- 后端：Spring Boot 3.2.5 + Spring Data JPA + Flyway + PostgreSQL（无 PostgreSQL 时可用 H2 同构替身）。
- 前端：Vue 3 + Vite，页面 `src/views/RenewalPage.vue`。
- 种子数据全部虚构：3 个会员（2 个 `ACTIVE`、1 个 `FROZEN`）、2 条历史订单、1 条续费记录。

运营反馈了三个问题：

1. **失败请求显示成功**：对冻结会员续费、金额非法、并发冲突（409）时，页面都提示「续费成功」，
   且后端在冻结会员失败后仍留下了一条订单和一条续费记录。
2. **连续续费第二次失败**：页面第一次续费成功后，再点一次续费会被后端判 409，但页面仍显示成功；
   页面上的到期时间与版本号从不刷新。
3. **并发续费丢更新**：对同一个会员同时发 10 次续费请求，10 个订单都写进去了，
   但会员到期时间只增加了 1 次（30 天），版本号也只增加了 1。

## 2. 复现步骤

```bash
# 后端（H2 快速复现；也可先 docker compose up -d postgres 走 PostgreSQL）
cd workspace/initial/backend && mvn -q -DskipTests package
java -jar target/b5-renewal-backend-1.0.0.jar --spring.profiles.active=h2 --server.port=8080

# 前端（另一个终端）
cd workspace/initial/frontend && npm ci
VITE_API_TARGET=http://127.0.0.1:8080 VITE_PORT=5173 npm run dev
```

- 浏览器打开 `http://127.0.0.1:5173`：默认会员 1，点击「续费」成功；
  再点一次「续费」应显示冲突错误，但初始实现显示「续费成功，订单号 undefined」且到期时间不变。
- 查询会员 3（冻结），点击「续费」：后端返回 422 但页面显示成功；
  `GET /api/members/3/renewals` 的 `total` 从 0 变成 1（脏数据）。
- 并发 10 次 `POST /api/renewals {"memberId":1,"amountCents":9900}`：到期时间只 +30 天而不是 +300 天。

## 3. 接口与页面契约（必须保持）

### 3.1 HTTP API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 200 `{"status":"UP","service":"b5-renewal-backend"}` |
| GET | `/api/members/{id}` | 200 `{id,name,status,expiresAt,version,orderCount,renewalCount}`；不存在 404 `MEMBER_NOT_FOUND` |
| GET | `/api/members/{id}/renewals` | 200 `{memberId,total,orders:[{orderNo,amountCents,expiresAtBefore,expiresAtAfter,createdAt}]}`；不存在 404 |
| POST | `/api/renewals` | 请求 `{memberId, amountCents, expectedVersion?}`；见下表 |

`POST /api/renewals` 行为：

- 成功：200，返回 `{orderNo, memberId, amountCents, expiresAtBefore, expiresAtAfter, memberVersion, status:"PAID"}`；
  `expiresAtAfter = expiresAtBefore + app.renewal-days 天`（默认 30 天）；
  `memberVersion = 原 version + 1`；订单与续费记录必须落库。
- `amountCents` 缺失或 `<= 0`：422 `{"code":"INVALID_AMOUNT","message":"..."}`，不落库。
- 会员不存在：404 `{"code":"MEMBER_NOT_FOUND","message":"..."}`，不落库。
- 会员非 `ACTIVE`（如 `FROZEN`）：422 `{"code":"MEMBER_INACTIVE","message":"..."}`，**且不得留下订单/续费记录**。
- 请求带 `expectedVersion` 且与当前 `version` 不一致：409
  `{"code":"RENEWAL_CONFLICT","message":"会员信息已更新，请刷新后重试","details":{"currentVersion":<当前版本>}}`，不落库。
- 错误响应体统一为 `{"code","message","details"?}`（注意不是 `error` 字段）。

### 3.2 页面契约

`RenewalPage.vue` 必须保留以下 `data-testid`：

`member-id`、`amount-cents`、`load-member`、`renew-button`、`member-info`、`member-name`、`member-status`、
`member-expires`、`member-version`、`message`（`data-kind="success"|"error"`）、`history-list`、`history-item`。

要求：

- 点击「续费」时把当前加载到的 `version` 作为 `expectedVersion` 发送。
- 只有 `res.ok` 时才显示成功；409 必须显示错误态且文案包含「刷新」；422/404 显示后端 `message`。
- 成功后用响应里的 `expiresAtAfter` / `memberVersion` 立即刷新会员卡片，并重新拉取续费记录，
  使连续第二次续费携带新版本号。
- 失败时不修改页面上的会员到期时间与版本号。

## 4. 约束与排除项

- 只改 `workspace/initial/` 或其副本内的代码；可改后端 `RenewalService` 事务/锁/校验顺序与前端 `RenewalPage.vue`，
  不得改接口路径、响应字段名、`data-testid` 与数据库迁移版本。
- 并发要求：同一会员 10 并发（不带 `expectedVersion`）必须 10 次全部成功且到期时间累加 10 次；
  同一会员 10 并发带同一个 `expectedVersion` 必须恰好 1 次 200、9 次 409，且只新增 1 条订单。
- 事务要求：会员状态校验、订单、续费记录、到期时间更新必须在同一事务边界内，任一步失败全部回滚。
- 排除项：不做 UI 重设计，不新增会员/订单表字段，不接入真实用户数据或生产凭证，不修改种子数据语义。
- 配置必须走环境变量/配置文件（`B5_SERVER_PORT`、`B5_DB_URL`、`B5_DB_USER`、`B5_DB_PASSWORD`、
  `B5_RENEWAL_DAYS`、`VITE_API_TARGET`、`VITE_PORT`、`B5_H2_URL`），不得在业务代码写死端口/地址/续费天数。

## 5. 三轮反馈演进（需求收敛记录）

- **第一轮（功能回归）**：运营发现冻结会员续费报错后仍生成订单与续费记录；
  要求失败请求必须整体回滚，且前端不能把 422/404 当成成功。
- **第二轮（页面与接口联动）**：第一次续费成功后立刻再续费，页面显示成功但实际收到 409；
  要求页面用响应刷新版本号与到期时间，并把 409 映射成包含「刷新」的错误提示。
- **第三轮（并发正确性）**：同会员并发 10 次续费只延长 30 天、版本只 +1；
  要求同会员续费串行化不丢更新，带相同 `expectedVersion` 的并发只允许 1 个成功，其余 409 且无脏数据；
  并发 10 请求的 P95 与错误率按 5 轮取中位数判定（阈值可用环境变量覆盖）。
