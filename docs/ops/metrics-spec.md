# 应用侧 `/metrics` 指标暴露规范（命名 · 标签 · 基数）

> 适用：会员空间平台全部 FastAPI 服务（数据中台/CRM、知识库/SOP、资源对接/商机、招商工作台、管理驾驶舱）。
> 规范版本：1.0.0（2026-11-29）　　配套文档：[运维手册·监控章节](runbook-monitoring.md)

---

## 1. 为什么要有这份规范

监控指标一旦带上个人标识，就等于**把个人信息写进了时序库**：Prometheus 会
按标签组合保留每一段时间序列，长期存在、难以删除，还可能被复制到备份与
看板截图里。客户统一技术约定要求「只用虚构的测试数据」「不得引入向境外
发送数据的第三方 SDK」，因此本规范把「**禁止把用户 ID、手机号等个人信息
作为指标标签**」从「文档里的提醒」变成「**代码里的硬约束**」：

* 指标注册时校验**标签名**（`app/ops/metrics.py::assert_safe_label_names`）；
* 写指标值时校验**标签值**（`assert_safe_label_value`：邮箱 / 手机号 / 长数字串 / UUID / 长十六进制串一律拒绝）；
* 违规 ⇒ 抛 `LabelSafetyError` ⇒ **请求直接 500**，而不是把脏数据写进监控。

对应测试：`tests/ops/test_metrics.py`、`tests/ops/test_metrics_endpoint.py`。

---

## 2. 指标命名规范

### 2.1 总体格式

```
msp_<子系统>_<指标名>_<单位/类型后缀>
```

* 前缀 **`msp_`**（member space platform）：全平台统一，避免与中间件自带的指标名冲突。
* 指标名只允许 `[a-zA-Z_:][a-zA-Z0-9_:]*`（Prometheus 规则），**统一小写 + 下划线**。
* 名称里**不出现**服务名、实例名、机房名（这些应该是**标签**）。

### 2.2 类型 / 单位后缀表

| 指标类型 | 必带后缀 | 例 | 说明 |
|---|---|---|---|
| 计数器 Counter | `_total` | `msp_http_requests_total` | 只增；查询用 `rate()` / `increase()` |
| 瞬时值 Gauge | 无后缀（语义自明） | `msp_queue_backlog_depth` | 可增可减；带 `_depth` / `_backlog` 表示「当前积压量」 |
| 直方图 Histogram | `_seconds` / `_bytes` / `_ratio` | `msp_http_request_duration_seconds` | 桶边界固定写在代码里，**不要**在查询时临时改 |
| 比率 | `_ratio`（0~1） | `msp_http_5xx_ratio` | 存 0~1 的比例，不要存 0~100 |
| 信息型 | `_info` | `msp_app_info` | 值恒为 1，其余信息放标签 |

### 2.3 单位后缀白名单

`_seconds`（秒）、`_milliseconds`（毫秒）、`_bytes`（字节）、`_ratio`（0~1 比例）、
`_count` / `_total`（次）、`_depth`（条/个的当前量）、`_queue`（队列）。

> ⚠️ 一个指标只能有一个单位后缀；同一指标不要混用「秒」和「毫秒」。

### 2.4 命名反例

| ❌ 不要这样 | ✅ 应该这样 | 原因 |
|---|---|---|
| `msp_login_total` | `msp_business_logins_total` | 业务指标统一 `msp_business_` 前缀，看板可批量筛选 |
| `msp_request_latency` | `msp_http_request_duration_seconds` | 单位后缀缺失 ⇒ 看板上单位靠猜 |
| `msp_iam_http_requests_total` | `msp_http_requests_total{service="iam"}` | 服务名应该是标签，不是指标名的一部分 |
| `msp_error_5xx_percent` | `msp_http_5xx_ratio` | 百分比要么 0~1 存比例并用 `percentunit`，要么存 0~100 并用 `percent`；本规范统一 `_ratio` 0~1 |

---

## 3. 标签规范

### 3.1 标签白名单（**只允许**下列标签名）

| 标签 | 取值 | 允许出现在 | 说明 |
|---|---|---|---|
| `service` | 服务名（`iam` / `crm` / `knowledge` / `opportunity` / `workbench` / `cockpit`） | 全部应用/业务指标 | 低基数（≤ 10） |
| `method` | HTTP 方法（`GET`/`POST`/…） | `msp_http_*` | 基数 ≤ 10 |
| `route` | **路由模板**（`/api/iam/auth/qr/{provider}/start`） | `msp_http_*` | 基数 = 路由条数（≤ 200） |
| `status_class` | `2xx` / `3xx` / `4xx` / `5xx` | `msp_http_*` | 基数 = 4 |
| `task` | 异步任务类型枚举 | `msp_async_task_*` | 基数 ≤ 50 |
| `result` | `success` / `failed` / `needs_review` | 任务、登录、AI 调用 | 基数 ≤ 5 |
| `queue` | 队列名枚举 | `msp_queue_backlog_depth`、`msp_business_ai_review_backlog` | 基数 ≤ 20 |
| `channel` | 渠道枚举（`miniapp`/`web`/`api`） | 活动报名 | 基数 ≤ 10 |
| `from_stage` / `to_stage` | 商机阶段枚举 | 商机状态变更 | 基数 ≤ 20 |
| `tool` | AI 工具名枚举（`meeting_summary` / `sop_draft` …） | AI 调用 | 基数 ≤ 30 |
| `platform` | 客户端平台枚举（`wechat` / `ios` / `android`） | 小程序报错 | 基数 ≤ 5 |
| `error_code` | 错误码枚举（如 `E1001`） | 小程序报错 | 基数 ≤ 100 |
| `version` / `env` | 版本号、环境名 | `msp_app_info` | 基数 ≤ 20 |

### 3.2 标签黑名单（**禁止**，代码里会直接抛异常）

| 类别 | 禁止的标签名（示例） | 原因 |
|---|---|---|
| 身份标识 | `user_id`、`uid`、`userid`、`employee_id`、`member_id`、`customer_id`、`external_user_id`、`corp_user_id`、`openid`、`unionid`、`session_id`、`device_id` | **个人信息**：时序库会永久留存，且无法「删除历史」 |
| 联系方式 | `phone`、`mobile`、`telephone`、`email`、`mail`、`name`、`real_name`、`display_name`、`username`、`login_name`、`id_card`、`address`、`ip`、`client_ip`、`x_forwarded_for`、`imei` | **个人信息**：同样无法事后补救 |
| 凭据 / 票据 | `password`、`token`、`access_token`、`refresh_token`、`secret`、`api_key`、`bind_ticket`、`state`、`qr_state`、`cookie`、`authorization` | **敏感**：票据进监控等于泄露 |
| 高基数 | `trace_id`、`span_id`、`request_id`、`timestamp`、`ts` | 每个请求都不同 ⇒ 标签爆炸 ⇒ Prometheus 内存与查询成本失控 |

> 规则是**子串匹配**的：`user_id_xxx`、`xxx_phone` 这类变体同样被拒。
> 完整清单见代码常量 `app/ops/metrics.py::FORBIDDEN_LABEL_NAMES` 与
> `FORBIDDEN_LABEL_NAME_SUBSTRINGS`。

### 3.3 标签值也要查（防「名字合法、值违规」）

即使标签名在白名单里，**值**也不许带个人信息。自动扫描规则：

| 特征 | 例子 | 处理 |
|---|---|---|
| 邮箱 | `zhangsan@corp.test` | 拒绝 |
| 手机号 / 连续 11 位以上数字 | `13800138000` | 拒绝 |
| UUID | `9f1c2b3a-…-…` | 拒绝（既是个人信息又是高基数） |
| 长十六进制串（≥16 位） | `a3f5…`（票据/令牌） | 拒绝 |
| 长度 > 120 字符 | 拼接了原始报文 | 拒绝 |

### 3.4 基数预算

* 单个指标的**标签组合数** ≤ 2 000；
* 单个 Prometheus 实例的**活跃序列数** ≤ 20 万（客户私有化环境按 3 台主机估算）；
* 每个标签的**取值数**：见 §3.1，**必须**在指标定义里写死枚举，不允许从请求参数里取值。

> **路由标签必须是模板**：真实路径（`/api/iam/auth/qr/wecom/callback?state=…`）
> 里既有一次性票据（敏感）又是每请求唯一（高基数）⇒ 中间件只取 Starlette
> 路由匹配后的 `route.path` 模板；匹配不到时统一记 `unmatched`，**绝不回落到原始路径**。

---

## 4. 暴露端点

| 项 | 值 |
|---|---|
| 路径 | `GET /metrics` |
| 实现 | `app/ops/routes.py`（挂载在 `app/main.py`） |
| 格式 | Prometheus exposition text format v0.0.4 |
| Content-Type | `text/plain; version=0.0.4; charset=utf-8` |
| 鉴权 | 应用层不做（部署侧用网络策略限制只允许监控网段访问） |
| 自我观测 | `/metrics` 自身的请求**不计入**请求量指标（避免自我放大） |
| 出网 | **无**：端点只输出指标，不含任何业务数据，也不调用任何外部服务 |

示例输出（截取，真实输出见 `docs/orders/2933.md` §测试输出）：

```
# HELP msp_http_requests_total 应用 HTTP 请求总数（按方法/路由/状态类别）
# TYPE msp_http_requests_total counter
msp_http_requests_total{method="GET",route="/healthz",service="iam",status_class="2xx"} 3
# HELP msp_http_request_duration_seconds 应用 HTTP 请求耗时（秒），P50/P95/P99 由 PromQL histogram_quantile 计算
# TYPE msp_http_request_duration_seconds histogram
msp_http_request_duration_seconds_bucket{le="0.05",method="GET",route="/healthz",service="iam",status_class="2xx"} 3
msp_http_request_duration_seconds_sum{method="GET",route="/healthz",service="iam",status_class="2xx"} 0.012
msp_http_request_duration_seconds_count{method="GET",route="/healthz",service="iam",status_class="2xx"} 3
```

---

## 5. 业务指标的对接点（其它工单怎么喂数据）

其它工单**不要自己造指标名**，直接调用 `app/ops/instrumentation.py` 的方法，
这样指标名与标签白名单只有一处定义：

| 业务动作 | 调用 | 指标 |
|---|---|---|
| 登录成功/失败 | `metrics.record_login(method="qr"｜"password", success=True/False)` | `msp_business_logins_total` |
| 活动报名 | `metrics.record_event_signup(channel="miniapp")` | `msp_business_event_signups_total` |
| 商机状态变更 | `metrics.record_opportunity_status_change(from_stage=…, to_stage=…)` | `msp_business_opportunity_status_changes_total` |
| AI 工具调用 | `metrics.record_ai_tool_call(tool=…, result=…)` | `msp_business_ai_tool_calls_total` |
| AI 复核队列积压 | `metrics.set_ai_review_backlog(queue=…, depth=…)` | `msp_business_ai_review_backlog` |
| 小程序前端报错 | `metrics.record_miniapp_client_error(platform=…, error_code=…)` | `msp_business_miniapp_client_errors_total` |
| 异步任务 | `metrics.record_async_task(task=…, result=…, duration_seconds=…)` | `msp_async_task_total` / `msp_async_task_duration_seconds` |
| 队列积压 | `metrics.set_queue_backlog(queue=…, depth=…)` | `msp_queue_backlog_depth` |

多进程部署时，每个进程建自己的 `PlatformMetrics`（`service` 标签不同），
看板按 `service` 聚合即可。

---

## 6. 自检清单（提交代码前对照）

- [ ] 新增指标的标签名都在 §3.1 白名单里
- [ ] 没有把用户 ID / 手机号 / 邮箱 / 票据放进任何标签（含值）
- [ ] 指标名带正确的类型与单位后缀
- [ ] 比率类指标存 0~1
- [ ] 直方图桶边界写在代码里（不随查询变化）
- [ ] 标签组合数在预算内（§3.4）
- [ ] `pytest tests/ops -q` 通过（其中包含黑名单与值级扫描的用例）
