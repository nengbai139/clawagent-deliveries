# Verifier Report — user-trajectory-api

- Target: `solution`
- Run ID: `rmy5h82raf4cf7c`
- Started (UTC): 2026-12-27T06:37:50.711Z
- Finished (UTC): 2026-12-27T06:37:51.939Z
- Runtime: Node v26.13.1, npm 11.20.0, linux arm64 (kernel 6.8.0-124-generic)
- Server: dynamically selected free port on 127.0.0.1, fresh temporary SQLite database

## Functional cases (15)

| # | Case | Description | Result | Detail |
|---|------|-------------|--------|--------|
| 1 | c01_health_ok | GET /health 无需鉴权，返回 200 {status:ok} | PASS | HTTP 200 |
| 2 | c02_post_event_requires_auth | POST /api/events 无 Authorization 返回 401 unauthorized | PASS | HTTP 401 |
| 3 | c03_get_trajectory_requires_auth | GET /api/trajectory/:userId 无 Authorization 返回 401 unauthorized | PASS | HTTP 401 |
| 4 | c04_post_event_creates | POST /api/events 合法载荷返回 201、idempotent=false 且 timestamp 归一化为 UTC ISO | PASS | HTTP 201 |
| 5 | c05_post_event_missing_userId | POST /api/events 缺 userId 返回 400 validation_error，fields 含 userId | PASS | HTTP 400 |
| 6 | c06_post_event_missing_eventType | POST /api/events 缺 eventType 返回 400 validation_error，fields 含 eventType | PASS | HTTP 400 |
| 7 | c07_post_event_missing_timestamp | POST /api/events 缺 timestamp 返回 400 validation_error，fields 含 timestamp | PASS | HTTP 400 |
| 8 | c08_post_event_invalid_timestamp | POST /api/events 非法 timestamp 返回 400 validation_error，fields 含 timestamp | PASS | HTTP 400 |
| 9 | c09_event_idempotent_duplicate | 同一 eventId 重复上报：首次 201，重复 200 idempotent=true，且该用户记录总数仍为 1 | PASS | first=HTTP 201, duplicate=HTTP 200 idempotent=true, total=1 |
| 10 | c10_trajectory_page1 | 轨迹查询第 1 页 pageSize=2：按 timestamp 降序返回 2 条与分页元数据 | PASS | request 1: HTTP 200, items=2 |
| 11 | c11_trajectory_page2_and_beyond_last | 轨迹查询第 2 页返回 p3/p2 且无重叠；超出末页 page=4 返回空列表与 hasNext=false | PASS | request 1: HTTP 200, items=2; request 2: HTTP 200, items=0 |
| 12 | c12_pageSize_zero_rejected | 分页边界 pageSize=0（下限 -1）返回 400 validation_error，fields 含 pageSize | PASS | HTTP 400 |
| 13 | c13_pageSize_101_rejected | 分页边界 pageSize=101（上限 +1）返回 400 validation_error，fields 含 pageSize | PASS | HTTP 400 |
| 14 | c14_trajectory_rate_limit_11th | 同一用户 1 分钟内前 10 次轨迹查询 200，第 11 次返回 429 rate_limited 且带 Retry-After | PASS | 10x HTTP 200, request 11=HTTP 429 retry-after=60 |
| 15 | c15_frontend_interaction | React 页面交互：填写并提交事件表单触发 POST /api/events、成功后清空输入；查询轨迹触发 GET 并渲染结果；429/401 错误态展示状态码 | PASS | FRONTEND CHECK PASS: calls=4 (POST /api/events, GET /api/trajectory/ui-user, 429, 401) |

## Performance

| Metric | Value | Threshold | Result |
|--------|-------|-----------|--------|
| Median response time (5 rounds, middle sample) | 1.35 ms | <= 100 ms | PASS |
| P95 response time (100 requests sorted ascending, #95) | 1.64 ms | <= 300 ms | PASS |
| Error rate (0/105 non-expected status) | 0.00% | <= 0.00% | PASS |
| Performance overall | | | PASS |

## Summary

- Functional: PASS 15 / FAIL 0 / SKIP 0
- Performance: PASS
- Overall: PASS