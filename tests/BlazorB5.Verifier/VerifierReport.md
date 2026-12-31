# VerifierReport · BlazorB5

`tests/BlazorB5.Verifier` 是与参考解完全解耦的黑盒验证器：只用 `System.Net.Http.HttpClient`
请求 `BLAZORB5_BASE_URL`（默认 `http://localhost:5080`）并解析状态码 / JSON / HTML，
不引用 `BlazorB5.Reference` 的任何程序集或内部类型。通过判据：进程退出码 0 且最后一行输出
`VERIFIER:PASS`；任一检查失败输出 `VERIFIER:FAIL` 并以退出码 1 结束。

## 检查项与阈值

| 检查名 | 断言 | 阈值 / 口径 |
|---|---|---|
| `startup.page_reachable` | `GET /members` 返回 200 | 仅要求 HTTP 200；失败立即终止 |
| `auth.unauthorized` | 无 Key 的 `/api/members`、无 Key 的 `/api/traces/1`、错误 Key 的 `/api/members` 均返回 401 | 三者全部等于 401 |
| `seed.members` | `GET /api/members?page=1&pageSize=20` | 返回 200；`items=20`；`total=200`（`BLAZORB5_EXPECT_MEMBERS` 可覆盖）；`page=1`；`pageSize=20` |
| `pagination.boundaries` | 会员 page=2 与 page=1 的 id 集合不相交且各 20 条；`pageSize=50` 返回 200 且 `items=min(50,total)`；`pageSize=51` 返回 400 或截断为 `items<=50 && pageSize<=50`；`page=0` 与 `pageSize=0` 返回 400；会员 1 轨迹 `pageSize=50` 第一页 50 条、第二页 `min(50,total-50)` 条（种子 total>=60）；轨迹 `pageSize=51` 同规则；未知会员 999999 返回 404 | 所有子断言同时成立 |
| `idempotency.replay` | 随机 `Idempotency-Key` 首次 `POST /api/traces` 返回 200/201 且 `id>0`；同 Key 重放返回 200 且 `id` 相同；重放前后 `GET /api/traces/1` 的 `total` 只 +1（两次写入合计）；缺失 `Idempotency-Key` 返回 400 | 所有子断言同时成立 |
| `performance.p95` | 顺序 10 次 `GET /api/members?page=1&pageSize=20`，统计耗时 | 样本数 n=10；升序排序后取第 `ceil(n×0.95)` 位（1-based，即 `ceil(9.5)=10`）为 P95；通过线 `P95 < 1500 ms`；错误率 = 非 200 次数 ÷ 总请求数，要求 `error_rate == 0` |
| `rate_limit.429` | 并发突发 200 个 `GET /api/members?page=1&pageSize=1` | 200 个响应中至少出现 1 个 429；检查结束后等待 1.2s 让固定窗口清零，保证重复运行可回归 |
| `interaction.pages` | `GET /members?page=1` 与 `?page=2` 各含 20 个 `data-testid="member-row"`（带 `data-member-id`）且 id 集合不相交、无 `data-testid="placeholder"`、分别含 `next-page`/`prev-page`；`GET /traces?memberId=1&page=1` 与 `?page=2` 各 20 个 `data-testid="trace-row"`（带 `data-trace-id`）且不相交、无 placeholder | 所有子断言同时成立；HTML 属性解析不绑定属性顺序 |

## 运行方式

```bash
# 终端 A：启动被测实现
ConnectionStrings__Default="Data Source=/tmp/blazorb5.db" \
ASPNETCORE_URLS=http://127.0.0.1:5080 Api__BaseAddress=http://127.0.0.1:5080 \
  dotnet run --project src/BlazorB5.Reference

# 终端 B：运行验证器
BLAZORB5_BASE_URL=http://127.0.0.1:5080 BLAZORB5_API_KEY=b5-dev-key \
  dotnet run --project tests/BlazorB5.Verifier
```

环境变量：

- `BLAZORB5_BASE_URL`：被测服务基地址（默认 `http://localhost:5080`）。
- `BLAZORB5_API_KEY`：调用 `/api/*` 的 `X-Api-Key`（默认 `b5-dev-key`）。
- `BLAZORB5_EXPECT_MEMBERS`：期望的会员总数（默认 `200`）。

反作弊与正确性多样性由 `tests/order20762/test_blazor_b5_task.py` 的工程师复核测试覆盖：
初始空壳、去掉鉴权、去掉幂等、去掉分页上限、去掉限流、页面硬编码数据 6 种实现必须使
verifier 返回 `VERIFIER:FAIL`；另一份正确实现（`pageSize>50` 截断而非 400、会员倒序分页）
必须返回 `VERIFIER:PASS`。