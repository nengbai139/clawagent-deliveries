"""`/metrics` 端点与 HTTP 指标中间件的测试。

重点验证：
* 端点能按 Prometheus 文本格式输出；
* **路由标签是模板**（不含票据 / 手机号等个人数据）；
* `/metrics` 自身不计入请求量；
* 业务指标（登录）能进到 `/metrics`；
* 输出里**不出现**任何被禁止的标签名。
"""

from __future__ import annotations

import re

from app.ops.instrumentation import create_platform_metrics

FORBIDDEN_LABEL_WORDS = (
    "user_id",
    "uid=",
    "employee_id",
    "phone",
    "mobile",
    "email",
    "token=",
    "bind_ticket",
    "trace_id",
    "request_id",
)


def test_metrics_endpoint_returns_prometheus_text(client):
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]
    body = response.text
    assert "# TYPE msp_http_requests_total counter" in body
    assert "# TYPE msp_http_request_duration_seconds histogram" in body
    assert "# TYPE msp_business_logins_total counter" in body


def test_http_requests_are_recorded_with_route_template(client):
    client.get("/healthz")
    body = client.get("/metrics").text
    assert 'msp_http_requests_total{method="GET",route="/healthz",service="iam",status_class="2xx"}' in body
    assert 'msp_http_request_duration_seconds_count{method="GET",route="/healthz"' in body


def test_metrics_endpoint_itself_is_not_counted(client):
    before = client.get("/metrics").text
    count_before = len(re.findall(r'msp_http_requests_total\{[^}]*\}', before))
    for _ in range(3):
        client.get("/metrics")
    after = client.get("/metrics").text
    count_after = len(re.findall(r'msp_http_requests_total\{[^}]*\}', after))
    # 样本条数不变（标签组合数不变）⇒ /metrics 请求没有自我计入
    assert count_before == count_after


def test_real_path_is_never_used_as_label(client):
    """真实路径里带手机号 ⇒ 标签里必须没有它（只允许路由模板）。"""
    redirect_uri = "https://portal.example.test/cb?phone=13800138000"
    client.get(f"/api/iam/auth/qr/fake/start?redirect_uri={redirect_uri}")
    body = client.get("/metrics").text
    assert "13800138000" not in body
    assert 'route="/api/iam/auth/qr/{provider}/start"' in body


def test_unknown_route_is_recorded_as_unmatched(client):
    client.get("/no-such-path")
    body = client.get("/metrics").text
    assert 'route="unmatched"' in body


def test_error_responses_are_recorded_with_status_class(client):
    client.post("/api/iam/auth/login", json={"username": "nobody", "password": "wrong"})
    body = client.get("/metrics").text
    assert 'status_class="4xx"' in body


def test_failed_login_is_recorded_as_business_metric(client):
    client.post("/api/iam/auth/login", json={"username": "nobody", "password": "wrong"})
    body = client.get("/metrics").text
    assert (
        'msp_business_logins_total{method="password",result="failed",service="iam"} 1' in body
    )


def test_successful_login_is_recorded_as_business_metric(client, make_employee):
    employee = make_employee(username="zhang.san", password="correct-horse-battery")
    response = client.post(
        "/api/iam/auth/login",
        json={"username": "zhang.san", "password": "correct-horse-battery"},
    )
    assert response.status_code == 200
    body = client.get("/metrics").text
    assert (
        'msp_business_logins_total{method="password",result="success",service="iam"} 1' in body
    )
    assert employee.id  # 虚构员工，仅用于确认 fixture 正常


def test_metrics_output_contains_no_forbidden_label_words(client):
    client.get("/healthz")
    client.post("/api/iam/auth/login", json={"username": "nobody", "password": "wrong"})
    body = client.get("/metrics").text
    for word in FORBIDDEN_LABEL_WORDS:
        assert word not in body, f"指标输出里出现了被禁止的标签/字段：{word}"


def test_business_metrics_helpers_do_not_leak_identity():
    """业务指标助手只接受枚举/聚合值，不接受任何身份标识。"""
    metrics = create_platform_metrics(service="iam")
    metrics.record_login(method="qr", success=True)
    metrics.record_event_signup(channel="miniapp")
    metrics.record_opportunity_status_change(from_stage="lead", to_stage="contacted")
    metrics.record_ai_tool_call(tool="meeting_summary", result="success")
    metrics.set_ai_review_backlog(queue="knowledge_review", depth=3)
    metrics.record_miniapp_client_error(platform="wechat", error_code="E1001")
    metrics.set_queue_backlog(queue="default", depth=7)
    metrics.record_async_task(task="import_members", result="success", duration_seconds=1.5)

    body = metrics.render()
    assert 'msp_business_ai_review_backlog{queue="knowledge_review",service="iam"} 3' in body
    assert 'msp_queue_backlog_depth{queue="default"} 7' in body
    assert 'msp_business_miniapp_client_errors_total{error_code="E1001",platform="wechat"' in body
    for word in FORBIDDEN_LABEL_WORDS:
        assert word not in body
