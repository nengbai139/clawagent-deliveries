"""`app/ops/metrics.py` 的单元测试。

覆盖两条关键承诺：
1. 指标与直方图的语义正确（能算出 P50/P95/P99、命中率等）；
2. **标签安全**：个人信息（用户 ID、手机号、邮箱…）作为标签时**直接抛异常**
   —— 这是「禁止把用户 ID、手机号作为指标标签」的代码级证据。
"""

from __future__ import annotations

import pytest

from app.ops.metrics import Counter
from app.ops.metrics import Gauge
from app.ops.metrics import Histogram
from app.ops.metrics import LabelSafetyError
from app.ops.metrics import MetricError
from app.ops.metrics import MetricsRegistry
from app.ops.metrics import assert_safe_label_names
from app.ops.metrics import assert_safe_label_value


def test_counter_renders_help_type_and_sample():
    registry = MetricsRegistry()
    counter = registry.counter("msp_demo_total", "演示计数器", ("route",))
    counter.inc(labels={"route": "/healthz"})
    counter.inc(labels={"route": "/healthz"})
    counter.inc(labels={"route": "/api/iam/auth/qr/{provider}/start"})

    text = registry.render()
    assert "# HELP msp_demo_total 演示计数器" in text
    assert "# TYPE msp_demo_total counter" in text
    assert 'msp_demo_total{route="/healthz"} 2' in text
    assert 'msp_demo_total{route="/api/iam/auth/qr/{provider}/start"} 1' in text


def test_gauge_set_inc_dec():
    registry = MetricsRegistry()
    gauge = registry.gauge("msp_queue_backlog_depth", "队列积压", ("queue",))
    gauge.set(10, labels={"queue": "default"})
    gauge.inc(5, labels={"queue": "default"})
    gauge.dec(3, labels={"queue": "default"})
    assert gauge.value(labels={"queue": "default"}) == 12
    assert 'msp_queue_backlog_depth{queue="default"} 12' in registry.render()


def test_histogram_buckets_sum_count_and_quantile():
    registry = MetricsRegistry()
    histogram = registry.histogram(
        "msp_demo_duration_seconds",
        "演示耗时",
        ("route",),
        buckets=(0.1, 0.5, 1.0),
    )
    for value in (0.05, 0.2, 0.8, 3.0):
        histogram.observe(value, labels={"route": "/x"})

    text = registry.render()
    assert "# TYPE msp_demo_duration_seconds histogram" in text
    assert 'msp_demo_duration_seconds_bucket{le="0.1",route="/x"} 1' in text
    assert 'msp_demo_duration_seconds_bucket{le="0.5",route="/x"} 2' in text
    assert 'msp_demo_duration_seconds_bucket{le="1",route="/x"} 3' in text
    assert 'msp_demo_duration_seconds_bucket{le="+Inf",route="/x"} 4' in text
    assert 'msp_demo_duration_seconds_count{route="/x"} 4' in text
    assert "msp_demo_duration_seconds_sum" in text

    # 分位数（近似口径与 Prometheus histogram_quantile 一致）
    assert histogram.quantile(0.5, labels={"route": "/x"}) == 0.5
    assert histogram.quantile(0.99, labels={"route": "/x"}) == 1.0


@pytest.mark.parametrize(
    "label_name",
    [
        "user_id",
        "uid",
        "employee_id",
        "member_id",
        "phone",
        "mobile",
        "email",
        "name",
        "id_card",
        "token",
        "secret",
        "bind_ticket",
        "state",
        "trace_id",
        "request_id",
        "user_id_hash",
        "customer_phone",
    ],
)
def test_forbidden_label_names_are_rejected(label_name):
    """个人信息 / 凭据 / 高基数标签 ⇒ 注册即失败。"""
    with pytest.raises(LabelSafetyError):
        assert_safe_label_names([label_name])
    with pytest.raises(LabelSafetyError):
        MetricsRegistry().counter("msp_demo_total", "演示", (label_name,))


@pytest.mark.parametrize(
    "value",
    [
        "zhangsan@corp.test",
        "13800138000",
        "138001380001234",
        "9f1c2b3a-1111-2222-3333-444455556666",
        "a3f5c1d9e8b7a6f5c4d3e2b1a09f8e7d",
        "x" * 200,
    ],
)
def test_personal_information_label_values_are_rejected(value):
    """标签名合法但**值**含个人信息 ⇒ 同样拒绝。"""
    with pytest.raises(LabelSafetyError):
        assert_safe_label_value("route", value)


def test_safe_label_names_and_values_pass():
    assert_safe_label_names(["service", "route", "status_class", "method"])
    assert_safe_label_value("route", "/api/iam/auth/qr/{provider}/start")
    assert_safe_label_value("service", "iam")


def test_label_value_is_escaped_in_exposition():
    registry = MetricsRegistry()
    counter = registry.counter("msp_demo_total", "演示", ("note",))
    counter.inc(labels={"note": 'a"b\\c\nd'})
    text = registry.render()
    assert 'msp_demo_total{note="a\\"b\\\\c\\nd"} 1' in text


def test_unknown_or_missing_labels_raise():
    registry = MetricsRegistry()
    counter = registry.counter("msp_demo_total", "演示", ("route",))
    with pytest.raises(MetricError):
        counter.inc(labels={"path": "/x"})
    with pytest.raises(MetricError):
        counter.inc(labels={})


def test_invalid_metric_name_and_duplicate_registration_raise():
    registry = MetricsRegistry()
    registry.counter("msp_demo_total", "演示")
    with pytest.raises(MetricError):
        registry.counter("msp_demo_total", "重复")
    with pytest.raises(MetricError):
        registry.counter("1bad-name", "非法名")


def test_counter_rejects_negative_increment():
    counter = Counter("msp_demo_total", "演示")
    with pytest.raises(MetricError):
        counter.inc(-1)


def test_histogram_rejects_negative_value():
    histogram = Histogram("msp_demo_seconds", "演示")
    with pytest.raises(MetricError):
        histogram.observe(-1.0)
