"""Prometheus 文本格式指标暴露（**零第三方依赖**，只用标准库）。

为什么自己写一个最小实现（而不是 `prometheus-client`）：

1. **标签规范要成为「代码层面的硬约束」**：客户统一约定「业务表统一含
   org_id / site_id / created_by」，而运营手册要求**禁止把用户 ID、手机号
   当指标标签**。如果只是写在文档里 ⇒ 迟早有人写错；把它做成**注册标签
   名 / 写标签值时直接抛异常** ⇒ 错的代码合不进去（见 §测试）。
2. **不引入额外依赖**：本单是「运维手册 + 面板配置」单，核心交付是文档与
   配置；应用侧只要暴露标准 `/metrics` 端点 ⇒ 自研一个几百行的最小实现
   足够，且避免与其它工单的依赖升级互相打架。
3. **不向境外发送数据**：本模块只有「写进内存 + 渲染成文本」两件事，
   不含任何网络出口。

对外只暴露三件事：

* `MetricsRegistry`：注册与渲染指标；
* `Counter` / `Gauge` / `Histogram`：三种 Prometheus 指标类型；
* `assert_safe_label_names()` / `assert_safe_label_value()`：标签合规校验。

文本格式（Prometheus exposition format v0.0.4）：

    # HELP msp_http_requests_total 应用 HTTP 请求数
    # TYPE msp_http_requests_total counter
    msp_http_requests_total{method="GET",route="/healthz",status_class="2xx",service="iam"} 3
"""

from __future__ import annotations

import math
import re
import threading
from typing import Iterable, Mapping, Sequence

__all__ = [
    "MetricError",
    "LabelSafetyError",
    "MetricsRegistry",
    "Counter",
    "Gauge",
    "Histogram",
    "assert_safe_label_names",
    "assert_safe_label_value",
    "escape_label_value",
    "escape_help",
    "METRIC_NAME_RE",
    "LABEL_NAME_RE",
    "FORBIDDEN_LABEL_NAMES",
    "FORBIDDEN_LABEL_NAME_SUBSTRINGS",
]


class MetricError(Exception):
    """指标定义或用法错误。"""


class LabelSafetyError(MetricError):
    """标签违反「禁止个人信息作为指标标签」的规范。"""


# Prometheus 命名规则：指标名可含 `:`, 标签名不可。
METRIC_NAME_RE = re.compile(r"^[a-zA-Z_:][a-zA-Z0-9_:]*$")
LABEL_NAME_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")

# ⚠️ **禁止作为指标标签的名字**（个人信息 / 凭据 / 高基数）。
#
# 这些名字一旦成为标签，Prometheus 里就会永久留存员工的个人身份信息
# ⇒ 违反「只用虚构测试数据」与数据最小化原则 ⇒ **代码里直接拒绝**。
FORBIDDEN_LABEL_NAMES = frozenset(
    {
        # 身份标识
        "user_id",
        "uid",
        "userid",
        "user",
        "employee_id",
        "employeeid",
        "member_id",
        "customer_id",
        "external_user_id",
        "corp_user_id",
        "openid",
        "unionid",
        "session_id",
        "device_id",
        # 联系方式与个人信息
        "phone",
        "mobile",
        "telephone",
        "email",
        "mail",
        "name",
        "real_name",
        "full_name",
        "display_name",
        "username",
        "login_name",
        "id_card",
        "idcard",
        "address",
        "ip",
        "client_ip",
        "x_forwarded_for",
        "imei",
        # 凭据 / 票据（既敏感又是高基数）
        "password",
        "passwd",
        "token",
        "access_token",
        "refresh_token",
        "secret",
        "api_key",
        "bind_ticket",
        "state",
        "qr_state",
        "cookie",
        "authorization",
        # 高基数（每请求唯一）
        "trace_id",
        "span_id",
        "request_id",
        "timestamp",
        "ts",
    }
)

# 名字里带这些片段的一律拒绝（覆盖 `user_id_xxx` / `xxx_phone` 之类）。
FORBIDDEN_LABEL_NAME_SUBSTRINGS = (
    "user_id",
    "userid",
    "phone",
    "mobile",
    "telephone",
    "email",
    "password",
    "secret",
    "token",
    "id_card",
    "idcard",
    "openid",
    "unionid",
)

# 标签**值**里的个人信息特征（即使标签名合法，也不许塞进去）。
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_CN_MOBILE_RE = re.compile(r"^1[3-9]\d{9}$")
_LONG_DIGITS_RE = re.compile(r"^\d{11,}$")
_HEX_TOKEN_RE = re.compile(r"^[0-9a-fA-F]{16,}$")
_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def assert_safe_label_names(names: Iterable[str]) -> None:
    """校验一组标签名合规（不合法直接抛 `LabelSafetyError`）。"""
    for name in names:
        if not LABEL_NAME_RE.match(name):
            raise MetricError(f"标签名不合法：{name!r}（只允许 [a-zA-Z_][a-zA-Z0-9_]*）")
        lowered = name.lower()
        if lowered in FORBIDDEN_LABEL_NAMES:
            raise LabelSafetyError(
                f"标签名 {name!r} 属于禁止清单（个人信息 / 凭据 / 高基数）"
                f" ⇒ 详见 docs/ops/metrics-spec.md"
            )
        for fragment in FORBIDDEN_LABEL_NAME_SUBSTRINGS:
            if fragment in lowered:
                raise LabelSafetyError(
                    f"标签名 {name!r} 含禁止片段 {fragment!r}（个人信息 / 凭据）"
                    f" ⇒ 详见 docs/ops/metrics-spec.md"
                )


def assert_safe_label_value(name: str, value: str) -> None:
    """校验标签**值**不含个人信息特征。

    标签名合法 ≠ 值合法：比如有人写 ``org_label="zhangsan@corp.test"`` ⇒
    邮箱进了 Prometheus ⇒ 一样泄露个人信息 ⇒ 这里做值级扫描。
    """
    if not isinstance(value, str):
        raise MetricError(f"标签 {name!r} 的值必须是字符串，收到 {type(value)!r}")
    if value == "":
        return
    if _EMAIL_RE.match(value):
        raise LabelSafetyError(f"标签 {name!r} 的值疑似邮箱地址 ⇒ 不允许把个人信息作为标签")
    if _CN_MOBILE_RE.match(value) or _LONG_DIGITS_RE.match(value):
        raise LabelSafetyError(f"标签 {name!r} 的值疑似手机号/长数字串 ⇒ 不允许把个人信息作为标签")
    if _HEX_TOKEN_RE.match(value) or _UUID_RE.match(value):
        raise LabelSafetyError(f"标签 {name!r} 的值疑似令牌/UUID（高基数且敏感）⇒ 不允许")
    if len(value) > 120:
        raise LabelSafetyError(f"标签 {name!r} 的值过长（{len(value)} 字符）⇒ 疑似拼接了原始数据")


def escape_label_value(value: str) -> str:
    """按 exposition 规范转义标签值。"""
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def escape_help(text: str) -> str:
    """按 exposition 规范转义 HELP 文本。"""
    return text.replace("\\", "\\\\").replace("\n", "\\n")


def _normalize_labels(
    labelnames: Sequence[str], labels: Mapping[str, str] | None
) -> tuple[tuple[str, str], ...]:
    """把标签映射规范化成**排序后的元组**，并校验名称与取值。"""
    if labels is None:
        labels = {}
    unknown = set(labels) - set(labelnames)
    if unknown:
        raise MetricError(f"未声明的标签：{sorted(unknown)}（已声明：{list(labelnames)}）")
    missing = set(labelnames) - set(labels)
    if missing:
        raise MetricError(f"缺少标签：{sorted(missing)}（已声明：{list(labelnames)}）")
    for name in labelnames:
        assert_safe_label_value(name, labels[name])
    return tuple(sorted((name, str(labels[name])) for name in labelnames))


def _format_labels(pairs: Sequence[tuple[str, str]]) -> str:
    if not pairs:
        return ""
    # 标签按名字排序输出（Prometheus 惯例，便于人读与 diff）
    inner = ",".join(
        f'{name}="{escape_label_value(value)}"' for name, value in sorted(pairs)
    )
    return "{" + inner + "}"


class _Metric:
    """指标基类：负责名字 / 标签校验与样本存储。"""

    metric_type = "untyped"

    def __init__(
        self,
        name: str,
        documentation: str,
        labelnames: Sequence[str] = (),
    ) -> None:
        if not METRIC_NAME_RE.match(name):
            raise MetricError(f"指标名不合法：{name!r}")
        assert_safe_label_names(labelnames)
        self.name = name
        self.documentation = documentation
        self.labelnames = tuple(labelnames)
        self._lock = threading.Lock()
        self._samples: dict[tuple[tuple[str, str], ...], float] = {}

    # -- 子类实现 ---------------------------------------------------------
    def _render_rows(self) -> list[tuple[str, tuple[tuple[str, str], ...], float]]:
        """返回 (样本名后缀, 标签, 值) 三元组列表。"""
        with self._lock:
            return [
                ("", labels, value)
                for labels, value in sorted(self._samples.items(), key=lambda item: item[0])
            ]

    def value(self, labels: Mapping[str, str] | None = None) -> float:
        """取当前值（未初始化时返回 0.0）。"""
        key = _normalize_labels(self.labelnames, labels)
        with self._lock:
            return self._samples.get(key, 0.0)


class Counter(_Metric):
    """只增不减的计数器（导出时带 `_total` 语义）。"""

    metric_type = "counter"

    def inc(self, amount: float = 1.0, labels: Mapping[str, str] | None = None) -> None:
        if amount < 0:
            raise MetricError(f"Counter {self.name} 不允许自减（amount={amount}）")
        key = _normalize_labels(self.labelnames, labels)
        with self._lock:
            self._samples[key] = self._samples.get(key, 0.0) + amount


class Gauge(_Metric):
    """可增可减的瞬时值。"""

    metric_type = "gauge"

    def set(self, value: float, labels: Mapping[str, str] | None = None) -> None:
        key = _normalize_labels(self.labelnames, labels)
        with self._lock:
            self._samples[key] = float(value)

    def inc(self, amount: float = 1.0, labels: Mapping[str, str] | None = None) -> None:
        key = _normalize_labels(self.labelnames, labels)
        with self._lock:
            self._samples[key] = self._samples.get(key, 0.0) + amount

    def dec(self, amount: float = 1.0, labels: Mapping[str, str] | None = None) -> None:
        self.inc(-amount, labels)


DEFAULT_BUCKETS = (
    0.005,
    0.01,
    0.025,
    0.05,
    0.1,
    0.25,
    0.5,
    1.0,
    2.5,
    5.0,
    10.0,
)


class Histogram(_Metric):
    """经典直方图（`_bucket` / `_sum` / `_count`），P50/P95/P99 由 PromQL 算。"""

    metric_type = "histogram"

    def __init__(
        self,
        name: str,
        documentation: str,
        labelnames: Sequence[str] = (),
        buckets: Sequence[float] = DEFAULT_BUCKETS,
    ) -> None:
        super().__init__(name, documentation, labelnames)
        ordered = tuple(sorted(float(b) for b in buckets))
        if any(b <= 0 for b in ordered):
            raise MetricError("直方图桶边界必须为正数")
        self.buckets = ordered
        self._lock = threading.Lock()
        self._counts: dict[tuple[tuple[str, str], ...], list[int]] = {}
        self._totals: dict[tuple[tuple[str, str], ...], int] = {}
        self._sums: dict[tuple[tuple[str, str], ...], float] = {}

    def observe(self, value: float, labels: Mapping[str, str] | None = None) -> None:
        if value < 0:
            raise MetricError(f"Histogram {self.name} 不接受负值（value={value}）")
        key = _normalize_labels(self.labelnames, labels)
        with self._lock:
            counts = self._counts.setdefault(key, [0] * len(self.buckets))
            for index, bound in enumerate(self.buckets):
                if value <= bound:
                    # 累积计数：每个 ≥ 值的桶都 +1 ⇒ counts[i] = 「值 ≤ 桶边界」的样本数
                    counts[index] += 1
            self._totals[key] = self._totals.get(key, 0) + 1
            self._sums[key] = self._sums.get(key, 0.0) + float(value)

    def count(self, labels: Mapping[str, str] | None = None) -> int:
        key = _normalize_labels(self.labelnames, labels)
        with self._lock:
            return self._totals.get(key, 0)

    def sum(self, labels: Mapping[str, str] | None = None) -> float:
        key = _normalize_labels(self.labelnames, labels)
        with self._lock:
            return self._sums.get(key, 0.0)

    def quantile(self, q: float, labels: Mapping[str, str] | None = None) -> float:
        """**近似**分位数（与 Prometheus `histogram_quantile` 同口径：取桶上界）。

        用途：单测断言分位数落在合理区间；正式看板请用 PromQL
        `histogram_quantile(0.95, sum by (le) (rate(..._bucket[5m])))`。
        """
        if not 0 <= q <= 1:
            raise MetricError(f"分位数必须在 [0,1]，收到 {q}")
        key = _normalize_labels(self.labelnames, labels)
        with self._lock:
            counts = self._counts.get(key, [0] * len(self.buckets))
            total = self._totals.get(key, 0)
            if total == 0:
                return 0.0
            target = q * total
            seen = 0
            for index, bound in enumerate(self.buckets):
                seen += counts[index]
                if seen >= target:
                    return bound
            return self.buckets[-1]

    def _render_rows(self) -> list[tuple[str, tuple[tuple[str, str], ...], float]]:
        rows: list[tuple[str, tuple[tuple[str, str], ...], float]] = []
        with self._lock:
            for key in sorted(self._counts.keys()):
                counts = self._counts[key]
                total = self._totals.get(key, 0)
                # 桶按边界升序输出，+Inf 永远在最后（Prometheus 惯例）
                for index, bound in enumerate(self.buckets):
                    rows.append(
                        (
                            "_bucket",
                            key + (("le", _fmt_bound(bound)),),
                            float(counts[index]),
                        )
                    )
                rows.append(("_bucket", key + (("le", "+Inf"),), float(total)))
                rows.append(("_sum", key, self._sums.get(key, 0.0)))
                rows.append(("_count", key, float(total)))
        return rows


def _fmt_bound(bound: float) -> str:
    if bound == int(bound):
        return str(int(bound))
    return repr(bound)


class MetricsRegistry:
    """指标注册表：持有指标并渲染成 Prometheus 文本格式。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._metrics: dict[str, _Metric] = {}

    def register(self, metric: _Metric) -> _Metric:
        with self._lock:
            existing = self._metrics.get(metric.name)
            if existing is not None:
                raise MetricError(f"指标名重复注册：{metric.name}")
            self._metrics[metric.name] = metric
        return metric

    def get(self, name: str) -> _Metric | None:
        return self._metrics.get(name)

    def names(self) -> list[str]:
        return sorted(self._metrics)

    def counter(
        self, name: str, documentation: str, labelnames: Sequence[str] = ()
    ) -> Counter:
        metric = Counter(name, documentation, labelnames)
        return self.register(metric)  # type: ignore[return-value]

    def gauge(
        self, name: str, documentation: str, labelnames: Sequence[str] = ()
    ) -> Gauge:
        metric = Gauge(name, documentation, labelnames)
        return self.register(metric)  # type: ignore[return-value]

    def histogram(
        self,
        name: str,
        documentation: str,
        labelnames: Sequence[str] = (),
        buckets: Sequence[float] = DEFAULT_BUCKETS,
    ) -> Histogram:
        metric = Histogram(name, documentation, labelnames, buckets)
        return self.register(metric)  # type: ignore[return-value]

    def render(self) -> str:
        """渲染成 Prometheus exposition 文本。"""
        lines: list[str] = []
        with self._lock:
            metrics = [self._metrics[name] for name in sorted(self._metrics)]
        for metric in metrics:
            lines.append(f"# HELP {metric.name} {escape_help(metric.documentation)}")
            lines.append(f"# TYPE {metric.name} {metric.metric_type}")
            for suffix, labels, value in metric._render_rows():
                lines.append(f"{metric.name}{suffix}{_format_labels(labels)} {value}")
        return "\n".join(lines) + "\n"

    def text(self) -> str:
        """带 Content-Type 语义的渲染（与 `render()` 相同，便于测试）。"""
        return self.render()
