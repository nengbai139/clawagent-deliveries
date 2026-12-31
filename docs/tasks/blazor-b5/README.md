# BlazorB5 · 会员轨迹接口联调（.NET 8 + Blazor Server）

## 任务背景

`src/BlazorB5.Initial/` 是一个可编译、可启动的 .NET 8 Blazor Server 单项目工程：
SQLite 数据库会自动建库并写入种子数据，但 API 控制器全部是返回 `501 not_implemented`
的空壳，`Members.razor` / `Traces.razor` 只有 `data-testid="placeholder"` 占位标记。

请在**初始工程**上实现「会员列表 + 会员轨迹」的页面与接口联动：

- 后端：ASP.NET Core Web API（控制器）+ EF Core 8 + SQLite，补齐鉴权、分页、幂等写入、限流。
- 前端：Blazor Server 页面通过服务端 `HttpClient`（`IHttpClientFactory` 命名客户端 `api`）
  调用本服务的 HTTP API 渲染分页表格，**不允许**在页面里硬编码数据或绕过接口直读数据库。

参考解在 `src/BlazorB5.Reference/`，黑盒验证器在 `tests/BlazorB5.Verifier/`。

## 运行

```bash
dotnet build BlazorB5.sln
cd src/BlazorB5.Initial && dotnet run          # 默认 http://localhost:5080
# 另开终端：
dotnet run --project tests/BlazorB5.Verifier  # 通过输出 VERIFIER:PASS
```

- 首次启动自动创建 SQLite 文件（`appsettings.json` 的 `ConnectionStrings:Default`）并写入种子数据：
  200 个会员（id 1..200）与 500 条轨迹（id 1..500），其中 id 1..60 的轨迹属于会员 1。
  种子行缺失时启动会自动补种；重复启动不会重复写入。
- 所有种子数据均为虚构（`example.test` 邮箱），不含任何真实数据或凭证。

## 接口契约

所有 `/api/*` 请求必须携带请求头 `X-Api-Key`（值取配置 `Auth:ApiKey`，默认 `b5-dev-key`；
配置为空时 fail-closed）。缺失或错误一律返回 **401** `{"error":"unauthorized"}`。

### `GET /api/members?page=1&pageSize=20`

- 返回 **200**：`{ "items": [Member...], "page": 1, "pageSize": 20, "total": 200 }`。
- `page` 默认 1，`pageSize` 默认取 `Api:DefaultPageSize`（20），上限 `Api:MaxPageSize`（50）。
- `page < 1` 或 `pageSize < 1` 返回 **400**；`pageSize > 上限` 返回 **400** 或截断到上限（二者均可）。
- 每项字段：`id, name, email, tier, joinedAt`。

### `GET /api/traces/{memberId}?page=1&pageSize=20`

- 返回与会员列表相同的分页信封；条目字段：`id, memberId, action, detail, occurredAt`。
- 轨迹按 `occurredAt` 降序（同时间按 `id` 降序）。
- 会员不存在返回 **404** `{"error":"member_not_found"}`；分页参数规则同上。

### `POST /api/traces`

- 请求头 `Idempotency-Key` 必填（非空，≤128 字符），缺失返回 **400** `{"error":"idempotency_key_required"}`。
- 请求体：`{ "memberId": 1, "action": "login", "detail": "可选", "occurredAt": "可选 ISO-8601" }`；
  `action` 必填；`memberId` 不存在返回 **404**；其余非法输入返回 **400**。
- 首次写入返回 **201** 与新建记录（含 `id`）。
- 相同 `Idempotency-Key` 重复提交返回 **200** 与**同一条**记录（`id` 不变），数据库不新增行；
  并发重复提交也必须只落一行（唯一索引兜底）。重复请求的请求体不再校验/覆盖原记录。

### 限流

- `/api/*` 按客户端 IP 固定窗口限流：默认 `RateLimit:PermitLimit=40` 次 / `RateLimit:WindowSeconds=1` 秒。
- 超限返回 **429** `{"error":"rate_limited"}` 并带 `Retry-After`（秒）。
- 非 `/api` 页面请求不计入限流窗口。

## 页面契约（Blazor Server）

- `/members?page=1`：每页 20 条（取 API 返回的 `pageSize`），每行
  `<tr data-testid="member-row" data-member-id="{id}">...</tr>`；翻页链接
  `data-testid="prev-page"` / `data-testid="next-page"`，`href` 为 `/members?page=N`；
  页面不得再出现 `data-testid="placeholder"`。
- `/traces?memberId=1&page=1`：每行
  `<tr data-testid="trace-row" data-trace-id="{id}">...</tr>`；翻页链接同理；
  缺少 `memberId` 时默认 1。
- 页面数据必须来自 `GET /api/members`、`GET /api/traces/{memberId}`（服务端 `HttpClient` 携带 `X-Api-Key`）。

## 配置项（`appsettings.json`，环境变量 `__` 分隔覆盖，修改后需重启）

| 配置键 | 默认值 | 作用 |
|---|---|---|
| `Urls` | `http://localhost:5080` | 监听地址（`ASPNETCORE_URLS` 环境变量优先） |
| `ConnectionStrings:Default` | `Data Source=blazorb5-initial.db` | SQLite 连接串 |
| `Auth:ApiKey` | `b5-dev-key` | `/api` 鉴权 Key |
| `Api:BaseAddress` | `http://localhost:5080` | 页面服务端 `HttpClient` 访问 API 的基地址 |
| `Api:DefaultPageSize` | `20` | 默认分页大小 |
| `Api:MaxPageSize` | `50` | 分页大小上限 |
| `RateLimit:PermitLimit` | `40` | 每窗口允许的 `/api` 请求数 |
| `RateLimit:WindowSeconds` | `1` | 限流窗口秒数 |
| `Seed:Members` / `Seed:Traces` | `200` / `500` | 种子会员 / 轨迹条数 |

## 验证器

`tests/BlazorB5.Verifier/Program.cs` 是独立黑盒 HTTP 验证器，不引用参考解程序集：

```bash
BLAZORB5_BASE_URL=http://localhost:5080 BLAZORB5_API_KEY=b5-dev-key \
  dotnet run --project tests/BlazorB5.Verifier
```

检查项：启动可达、未鉴权 401、种子 200 会员、分页边界（`pageSize=50/51`、`page=0`、
未知会员 404）、幂等重放（同 Key 返回 200 同 id、总数只 +1、缺 Key 400）、
10 次采样 P95 < 1500ms（`ceil(n×0.95)` 取位）、突发 200 并发触发 429、
页面翻页（两页各 20 行且 id 不重叠、无 placeholder、有翻页链接）。
全部通过输出 `VERIFIER:PASS`，任一失败输出 `VERIFIER:FAIL` 并以非 0 退出。
阈值口径见 `tests/BlazorB5.Verifier/VerifierReport.md`。