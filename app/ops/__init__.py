"""运维可观测性（指标暴露）相关能力。

* `app.ops.metrics`：Prometheus 文本格式的最小实现 + 标签安全校验；
* `app.ops.instrumentation`：平台标准指标集（四层指标中的应用/业务部分）；
* `app.ops.middleware`：HTTP 请求指标中间件；
* `app.ops.routes`：`/metrics` 抓取端点。

规范见 `docs/ops/metrics-spec.md`，监控章节见 `docs/ops/runbook-monitoring.md`。
"""
