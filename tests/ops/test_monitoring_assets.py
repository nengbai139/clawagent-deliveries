"""监控资产（指标清单 / 看板 / 采集配置 / 文档）的一致性测试。

这些测试就是**验收标准 1~4 的可执行版本**：

1. 四层指标清单覆盖基础设施 / 中间件 / 应用 / 业务，且每个指标都有采集方式与正常范围；
2. 4 个面板 JSON 结构完整、PromQL 只引用清单里的指标、清单里的指标都被面板引用；
3. 标签规范明确禁止用户 ID / 手机号等个人信息；
4. 采集组件全部自托管（无 remote_write / 无外部告警通道 / 无境外托管监控服务）。
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CATALOG_PATH = REPO_ROOT / "ops" / "monitoring" / "metric_catalog.json"
DASHBOARD_DIR = REPO_ROOT / "ops" / "monitoring" / "grafana" / "dashboards"
PROMETHEUS_YML = REPO_ROOT / "ops" / "monitoring" / "prometheus" / "prometheus.yml"
COMPOSE_PATH = REPO_ROOT / "ops" / "monitoring" / "docker-compose.yml"
SPEC_DOC = REPO_ROOT / "docs" / "ops" / "metrics-spec.md"
RUNBOOK_DOC = REPO_ROOT / "docs" / "ops" / "runbook-monitoring.md"
SCREENSHOT_DIR = REPO_ROOT / "docs" / "ops" / "screenshots"

EXPECTED_DASHBOARDS = {
    "dashboard_infrastructure.json": "msp-infra",
    "dashboard_database_cache.json": "msp-middleware",
    "dashboard_application.json": "msp-app",
    "dashboard_business.json": "msp-business",
}

LAYERS = {"infra", "middleware", "app", "business"}

# PromQL 里允许出现、但不是指标名的标识符
PROMQL_KEYWORDS = {
    "by",
    "without",
    "on",
    "ignoring",
    "group_left",
    "group_right",
    "offset",
    "bool",
    "and",
    "or",
    "unless",
    "le",
    "job",
    "instance",
    "quantile",
    # 聚合函数（`sum by (...)` 里的 sum 不会被「函数调用」正则去掉）
    "sum",
    "avg",
    "max",
    "min",
    "count",
    "topk",
    "bottomk",
    "stddev",
    "stdvar",
}

# 允许出现在 `by (...)` 分组里的标签名（白名单 ⇒ 顺带保证看板不按个人信息分组）
ALLOWED_GROUPING_LABELS = {
    "service",
    "method",
    "route",
    "status_class",
    "task",
    "result",
    "queue",
    "channel",
    "from_stage",
    "to_stage",
    "tool",
    "platform",
    "error_code",
    "version",
    "env",
    "le",
    "device",
    "mountpoint",
    "datname",
    "tablename",
    "schemaname",
    "instance",
    "job",
}


@pytest.fixture(scope="module")
def catalog() -> dict:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def dashboards() -> dict[str, dict]:
    return {
        path.name: json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(DASHBOARD_DIR.glob("*.json"))
    }


def _known_metric_names(catalog: dict) -> set[str]:
    names: set[str] = set()
    for metric in catalog["metrics"]:
        names.add(metric["metric"])
        names.update(metric.get("related_metrics", []))
        names.update(metric.get("source_metrics", []))
        # 直方图在 exposition 里还有 _bucket / _sum / _count 三种样本名
        names.add(metric["metric"] + "_bucket")
        names.add(metric["metric"] + "_sum")
        names.add(metric["metric"] + "_count")
    return names


def _identifiers_in_expr(expr: str) -> set[str]:
    """提取 PromQL 里「像指标名」的标识符（排除函数名、标签名、字符串）。"""
    text = re.sub(r'"[^"]*"', " ", expr)          # 去掉字符串字面量
    text = re.sub(r"\{[^}]*\}", " ", text)          # 去掉标签匹配块
    text = re.sub(r"\b[a-zA-Z_][a-zA-Z0-9_]*\s*\(", " ", text)  # 去掉函数调用
    text = re.sub(r"\[[^\]]*\]", " ", text)         # 去掉区间选择器
    text = re.sub(r"\bby\s*\([^)]*\)", " ", text)   # 去掉 by (...) 分组标签
    tokens = re.findall(r"(?<![\w])([a-zA-Z_:][a-zA-Z0-9_:]*)", text)
    return {
        token
        for token in tokens
        if token not in PROMQL_KEYWORDS and token not in ALLOWED_GROUPING_LABELS
    }


def _grouping_labels(expr: str) -> set[str]:
    """取出 `by (...)` / `without (...)` 里的标签名。"""
    labels: set[str] = set()
    for group in re.findall(r"\b(?:by|without)\s*\(([^)]*)\)", expr):
        for item in group.split(","):
            item = item.strip()
            if item:
                labels.add(item)
    return labels


def _normalize(expr: str) -> str:
    return re.sub(r"\s+", "", expr)


# ---------------------------------------------------------------- 验收标准 1


def test_catalog_covers_four_layers(catalog):
    layers = {metric["layer"] for metric in catalog["metrics"]}
    assert layers == LAYERS, f"四层必须齐全，实际：{layers}"
    for layer in LAYERS:
        assert any(metric["layer"] == layer for metric in catalog["metrics"])


def test_every_metric_has_meaning_collection_unit_and_normal_range(catalog):
    required = ("metric", "layer", "meaning", "collection", "unit", "normal_range", "exporter", "promql")
    for metric in catalog["metrics"]:
        for field in required:
            assert metric.get(field), f"指标 {metric.get('metric')} 缺少字段 {field}"
        assert metric["layer"] in LAYERS
        # 正常范围要给出可判定的阈值
        assert re.search(r"[0-9]", metric["normal_range"]), f"{metric['metric']} 的正常范围没有数值"


def test_metric_names_are_unique_and_well_formed(catalog):
    names = [metric["metric"] for metric in catalog["metrics"]]
    assert len(names) == len(set(names))
    for name in names:
        assert re.match(r"^[a-zA-Z_:][a-zA-Z0-9_:]*$", name), name


def test_catalog_layer_names_are_the_four_layers(catalog):
    assert len(catalog["layers"]) == 4
    assert [layer["key"] for layer in catalog["layers"]] == [
        "infra",
        "middleware",
        "app",
        "business",
    ]


def test_runbook_lists_every_metric_of_the_catalog(catalog, dashboards):
    doc = RUNBOOK_DOC.read_text(encoding="utf-8")
    for metric in catalog["metrics"]:
        assert f"`{metric['metric']}`" in doc, f"运维手册缺少指标 {metric['metric']}"
    for layer_name in ("① 基础设施", "② 中间件", "③ 应用", "④ 业务"):
        assert layer_name in doc


def test_catalog_table_in_runbook_is_in_sync_with_catalog():
    """运维手册里的指标清单表由 catalog 渲染 ⇒ 不允许手改漂移。"""
    result = subprocess.run(
        [sys.executable, "scripts/render_metric_catalog.py", "--check"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


# ---------------------------------------------------------------- 验收标准 2


def test_four_dashboards_exist(dashboards):
    assert set(dashboards) == set(EXPECTED_DASHBOARDS)


def test_dashboard_structure_is_importable(dashboards):
    for filename, dashboard in dashboards.items():
        assert dashboard["uid"] == EXPECTED_DASHBOARDS[filename]
        assert dashboard["title"]
        assert dashboard["schemaVersion"] >= 30
        assert dashboard["panels"], f"{filename} 没有面板"
        panel_ids = [panel["id"] for panel in dashboard["panels"]]
        assert len(panel_ids) == len(set(panel_ids)), f"{filename} 面板 id 重复"
        for panel in dashboard["panels"]:
            assert panel["title"]
            assert panel["type"] == "timeseries"
            assert panel["datasource"]["uid"] == "prometheus"
            assert panel["gridPos"]["w"] > 0 and panel["gridPos"]["h"] > 0
            assert panel["targets"], f"{filename} 的面板 {panel['title']} 没有查询"
            for target in panel["targets"]:
                assert target["expr"].strip()
                assert target["datasource"]["uid"] == "prometheus"


def test_dashboard_expressions_only_use_catalog_metrics(catalog, dashboards):
    known = _known_metric_names(catalog)
    unknown: list[str] = []
    for filename, dashboard in dashboards.items():
        for panel in dashboard["panels"]:
            for target in panel["targets"]:
                for identifier in _identifiers_in_expr(target["expr"]):
                    if identifier not in known:
                        unknown.append(f"{filename}/{panel['title']}: {identifier}")
    assert not unknown, "看板引用了指标清单之外的指标：" + ", ".join(unknown)


def test_dashboards_only_group_by_allowed_labels(dashboards):
    """`by (...)` 只能出现白名单标签 ⇒ 看板不会按个人信息分组。"""
    offenders: list[str] = []
    for filename, dashboard in dashboards.items():
        for panel in dashboard["panels"]:
            for target in panel["targets"]:
                for label in _grouping_labels(target["expr"]):
                    if label not in ALLOWED_GROUPING_LABELS:
                        offenders.append(f"{filename}/{panel['title']}: {label}")
    assert not offenders, "看板按不在白名单里的标签分组：" + ", ".join(offenders)


def test_every_catalog_metric_is_used_by_some_dashboard(catalog, dashboards):
    """清单里的每个指标都要在看板上出现（直接指标查名字，派生指标比对公式）。"""
    all_exprs = [
        target["expr"]
        for dashboard in dashboards.values()
        for panel in dashboard["panels"]
        for target in panel["targets"]
    ]
    normalized = [_normalize(expr) for expr in all_exprs]
    missing: list[str] = []
    for metric in catalog["metrics"]:
        if metric.get("derived"):
            formula = _normalize(metric["promql"])
            if not any(formula in expr for expr in normalized):
                missing.append(metric["metric"])
        elif not any(metric["metric"] in expr for expr in all_exprs):
            missing.append(metric["metric"])
    assert not missing, "以下指标没有出现在任何面板里：" + ", ".join(missing)


def test_dashboard_metric_names_are_consistent_with_catalog_dashboard_field(catalog, dashboards):
    uid_by_file = {filename: dashboard["uid"] for filename, dashboard in dashboards.items()}
    for metric in catalog["metrics"]:
        assert metric["dashboard"] in uid_by_file.values()


def test_dashboards_are_in_sync_with_generator_script():
    result = subprocess.run(
        [sys.executable, "scripts/build_dashboards.py", "--check"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr



def test_demo_metrics_cover_dashboard_rates():
    import importlib.util

    path = REPO_ROOT / "ops" / "monitoring" / "demo" / "metrics_server.py"
    spec = importlib.util.spec_from_file_location("msp_demo_metrics", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    early = mod.exposition(1700000000)
    later = mod.exposition(1700000100)
    for name in (
        "msp_http_requests_total",
        "msp_http_request_duration_seconds_bucket",
        "msp_async_task_total",
        "msp_business_logins_total",
        "msp_business_ai_tool_calls_total",
        "msp_queue_backlog_depth",
    ):
        assert name in later
    assert 'status_class="5xx"' in later
    assert 'le="+Inf"' in later
    assert later != early


def test_screenshots_exist_for_every_dashboard(dashboards):
    """每个看板都要有对应截图（由同一批 JSON + 虚构流量渲染）。"""
    assert SCREENSHOT_DIR.is_dir()
    files = {path.name for path in SCREENSHOT_DIR.glob("*.svg")}
    for filename in EXPECTED_DASHBOARDS:
        stem = filename.replace(".json", ".svg")
        assert stem in files, f"缺少截图 {stem}"
        content = (SCREENSHOT_DIR / stem).read_text(encoding="utf-8")
        assert len(content) > 20_000, f"{stem} 内容过小，疑似渲染失败"
        assert "<svg" in content and "</svg>" in content


def test_fake_traffic_and_screenshot_scripts_run(tmp_path):
    """离线复核：虚构流量生成 + 截图渲染能跑通（用临时目录，不污染仓库）。"""
    traffic = tmp_path / "fake_traffic.json"
    result = subprocess.run(
        [sys.executable, "scripts/generate_fake_traffic.py", "--out", str(traffic)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(traffic.read_text(encoding="utf-8"))
    assert payload["panels"], "虚构流量里没有面板数据"
    assert payload["seed"], "虚构流量必须带固定种子（可复现）"

    out_dir = tmp_path / "screenshots"
    result = subprocess.run(
        [
            sys.executable,
            "scripts/render_panel_screenshots.py",
            "--fake-traffic",
            str(traffic),
            "--out-dir",
            str(out_dir),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    rendered = sorted(path.name for path in out_dir.glob("*.svg"))
    assert rendered == sorted(name.replace(".json", ".svg") for name in EXPECTED_DASHBOARDS)


# ---------------------------------------------------------------- 验收标准 3


def test_metrics_spec_forbids_personal_information_labels():
    doc = SPEC_DOC.read_text(encoding="utf-8")
    for word in ("user_id", "uid", "phone", "mobile", "email", "id_card", "token"):
        assert word in doc, f"标签规范里没有点名禁止 {word}"
    assert "禁止" in doc
    assert "个人信息" in doc


def test_no_dashboard_or_catalog_uses_personal_information_labels(catalog, dashboards):
    forbidden = ("user_id", "employee_id", "phone", "mobile", "email", "id_card", "trace_id")
    blob = CATALOG_PATH.read_text(encoding="utf-8")
    for filename, dashboard in dashboards.items():
        blob += json.dumps(dashboard, ensure_ascii=False)
    for word in forbidden:
        # 规范文档里可以解释「为什么禁止」，但清单与看板里不能出现这些标签
        assert f'"{word}"' not in blob, f"清单/看板里出现了被禁止的标签 {word}"


def test_application_code_rejects_forbidden_labels():
    """代码层面拒绝个人信息标签（与 metrics-spec.md 的承诺一致）。"""
    from app.ops.metrics import LabelSafetyError
    from app.ops.metrics import assert_safe_label_names

    with pytest.raises(LabelSafetyError):
        assert_safe_label_names(["user_id"])
    with pytest.raises(LabelSafetyError):
        assert_safe_label_names(["phone"])


# ---------------------------------------------------------------- 验收标准 4


def _strip_comments(text: str) -> str:
    """去掉 YAML 注释行（注释里可以写「没有 remote_write」这类说明）。"""
    return "\n".join(
        line for line in text.splitlines() if not line.strip().startswith("#")
    )


def test_prometheus_config_has_no_remote_write_and_no_external_alerting():
    text = PROMETHEUS_YML.read_text(encoding="utf-8")
    config = _strip_comments(text)
    assert "remote_write" not in config
    assert "alerting" not in config
    assert "alertmanagers" not in config
    # 任何 http(s) 目标都必须是本机 / compose 网络内的服务
    for url in re.findall(r"https?://[^\s\"']+", config):
        assert re.match(r"https?://(localhost|127\.0\.0\.1)(:[0-9]+)?/?", url), (
            f"prometheus.yml 里出现了非本地 URL：{url}"
        )
    # 目标只能是本机 / compose 网络内的服务
    targets = re.findall(r'"([a-zA-Z0-9_.\-]+:\d+)"', config)
    assert targets, "prometheus.yml 里没有抓取目标"
    allowed_suffixes = (
        "node-exporter:9100",
        "postgres-exporter:9187",
        "redis-exporter:9121",
        "msp-metrics:8000",
        "localhost:9090",
    )
    for target in targets:
        assert target in allowed_suffixes, f"抓取目标 {target} 不是自托管组件"


def test_compose_only_uses_self_hosted_open_source_images():
    text = COMPOSE_PATH.read_text(encoding="utf-8")
    config = _strip_comments(text)
    images = re.findall(r"image:\s*([^\s]+)", config)
    assert images
    allowed_repositories = (
        "prom/prometheus",
        "grafana/grafana",
        "prom/node-exporter",
        "prometheuscommunity/postgres-exporter",
        "oliver006/redis_exporter",
        "postgres",
        "redis",
        "python",
    )
    for image in images:
        repository = image.rsplit(":", 1)[0]
        assert repository in allowed_repositories, f"镜像 {image} 不在自托管白名单里"
    # 没有任何境外托管监控 / 外发通道的配置
    for banned in ("remote_write", "webhook", "smtp", "slack", "telegram", "dingtalk"):
        assert banned not in config.lower(), f"compose 里出现了外发通道相关配置：{banned}"
    # 也不允许出现外部 URL（数据源、告警接收端等）；本地地址除外
    for url in re.findall(r"https?://[^\s\"']+", config):
        assert re.match(r"https?://(localhost|127\.0\.0\.1)(:[0-9]+)?/?", url), (
            f"compose 里出现了非本地 URL：{url}"
        )


def test_compose_binds_ports_to_loopback_only():
    text = COMPOSE_PATH.read_text(encoding="utf-8")
    for line in text.splitlines():
        line = line.strip()
        # 只看「端口映射」：形如 "127.0.0.1:9090:9090"
        match = re.match(r'-\s*"([0-9.]+):([0-9]+):([0-9]+)"$', line)
        if match:
            host = match.group(1)
            assert host == "127.0.0.1", f"端口未绑定回环地址：{line}"


def test_runbook_declares_self_hosting():
    doc = RUNBOOK_DOC.read_text(encoding="utf-8")
    assert "自托管" in doc
    assert "remote_write" in doc  # 明确写出「没有 remote_write」
    assert "境外" in doc
