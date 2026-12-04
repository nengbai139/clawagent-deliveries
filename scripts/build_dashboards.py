#!/usr/bin/env python3
"""生成 4 个 Grafana 看板 JSON（基础设施 / 数据库与缓存 / 应用接口 / 业务概览）。

为什么用脚本生成而不是手写 JSON：
- 看板**必须能导入**（Grafana 对 JSON 结构很挑：uid / panels / gridPos /
  datasource 都要有）⇒ 手写 800 行 JSON 很容易出错 ⇒ 由脚本统一模板生成，
  出错时改一处即可；
- 生成的 JSON **已入库**，评审可以直接 `docker compose` 起监控环境后导入；
- 面板里的 PromQL **必须引用指标清单里的指标名** ⇒ 由 `tests/ops/
  test_monitoring_assets.py` 交叉校验（脚本改坏了 ⇒ 测试就红）。

用法：
    python3 scripts/build_dashboards.py          # 写入 ops/monitoring/grafana/dashboards/
    python3 scripts/build_dashboards.py --check  # 只校验已生成的 JSON 与本脚本一致（CI 用）
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = REPO_ROOT / "ops" / "monitoring" / "grafana" / "dashboards"

DATASOURCE = {"type": "prometheus", "uid": "prometheus"}
SCHEMA_VERSION = 39
GRAFANA_VERSION = "11.1.0"


def _panel(
    panel_id: int,
    title: str,
    exprs: list[tuple[str, str]],
    unit: str,
    *,
    stack: bool = False,
    description: str = "",
) -> dict:
    """构造一个 timeseries 面板。`exprs` 为 [(PromQL, 图例格式)] 列表。"""
    targets = []
    for index, (expr, legend) in enumerate(exprs, start=1):
        targets.append(
            {
                "datasource": DATASOURCE,
                "editorMode": "code",
                "expr": expr,
                "legendFormat": legend,
                "range": True,
                "refId": chr(ord("A") + index - 1),
            }
        )
    return {
        "id": panel_id,
        "type": "timeseries",
        "title": title,
        "description": description,
        "datasource": DATASOURCE,
        "gridPos": {"h": 8, "w": 12, "x": (panel_id - 1) % 2 * 12, "y": (panel_id - 1) // 2 * 8},
        "targets": targets,
        "fieldConfig": {
            "defaults": {
                "unit": unit,
                "color": {"mode": "palette-classic"},
                "custom": {
                    "drawStyle": "line",
                    "lineWidth": 2,
                    "fillOpacity": 10 if stack else 0,
                    "showPoints": "never",
                    "spanNulls": False,
                    "stacking": {"mode": "normal" if stack else "none", "group": "A"},
                },
                "min": 0,
            },
            "overrides": [],
        },
        "options": {
            "legend": {"displayMode": "table", "placement": "bottom", "calcs": ["mean", "max", "lastNotNull"]},
            "tooltip": {"mode": "multi", "sort": "desc"},
        },
    }


def _dashboard(uid: str, title: str, description: str, panels: list[dict]) -> dict:
    return {
        "annotations": {"list": []},
        "editable": True,
        "fiscalYearStartMonth": 0,
        "graphTooltip": 1,
        "id": None,
        "links": [],
        "liveNow": False,
        "panels": panels,
        "refresh": "1m",
        "schemaVersion": SCHEMA_VERSION,
        "tags": ["msp", "会员空间平台", "自托管监控"],
        "templating": {"list": []},
        "time": {"from": "now-6h", "to": "now"},
        "timepicker": {},
        "timezone": "browser",
        "title": title,
        "uid": uid,
        "version": 1,
        "weekStart": "",
        "description": description,
    }


def build_dashboards() -> dict[str, dict]:
    infra = _dashboard(
        "msp-infra",
        "MSP · 基础设施",
        "第 1 层：主机 CPU / 内存 / 磁盘 / inode / 网络出入流量（node_exporter，自托管）",
        [
            _panel(
                1,
                "主机 CPU 使用率",
                [
                    (
                        '1 - avg(rate(node_cpu_seconds_total{mode="idle"}[5m]))',
                        "CPU 使用率",
                    )
                ],
                "percentunit",
                description="来自 node_exporter 的 node_cpu_seconds_total；>0.85 持续 10 分钟告警",
            ),
            _panel(
                2,
                "主机内存使用率",
                [
                    (
                        "1 - (sum(node_memory_MemAvailable_bytes) / sum(node_memory_MemTotal_bytes))",
                        "内存使用率",
                    )
                ],
                "percentunit",
                description=">0.90 持续 10 分钟告警",
            ),
            _panel(
                3,
                "磁盘使用率（按挂载点）",
                [
                    (
                        '1 - (node_filesystem_avail_bytes{fstype!~"tmpfs|overlay|squashfs"} '
                        '/ node_filesystem_size_bytes{fstype!~"tmpfs|overlay|squashfs"})',
                        "{{mountpoint}}",
                    )
                ],
                "percentunit",
                description=">0.85 告警；数据盘 >0.75 预警",
            ),
            _panel(
                4,
                "inode 使用率（按挂载点）",
                [
                    (
                        '1 - (node_filesystem_files_free{fstype!~"tmpfs|overlay|squashfs"} '
                        '/ node_filesystem_files{fstype!~"tmpfs|overlay|squashfs"})',
                        "{{mountpoint}}",
                    )
                ],
                "percentunit",
                description="小文件多时先于磁盘容量告警；>0.80 告警",
            ),
            _panel(
                5,
                "网络出入流量（每秒）",
                [
                    (
                        'rate(node_network_receive_bytes_total{device!="lo"}[5m])',
                        "入 {{device}}",
                    ),
                    (
                        'rate(node_network_transmit_bytes_total{device!="lo"}[5m])',
                        "出 {{device}}",
                    ),
                ],
                "Bps",
                description="入/出方向分开看，突增常是批量同步或备份",
            ),
            _panel(
                6,
                "系统负载（1/5/15 分钟）",
                [
                    ("node_load1", "load1"),
                    ("node_load5", "load5"),
                    ("node_load15", "load15"),
                ],
                "short",
                description="load1 持续 > 核数说明算力吃紧",
            ),
        ],
    )

    middleware = _dashboard(
        "msp-middleware",
        "MSP · 数据库与缓存",
        "第 2 层：PostgreSQL / Redis / 队列（postgres_exporter + redis_exporter + 应用侧队列探针）",
        [
            _panel(
                1,
                "PostgreSQL 连接数",
                [("pg_stat_activity_count", "活动连接数")],
                "short",
                description="连接池上限的 80% 预警；超过 max_connections 即拒绝新连接",
            ),
            _panel(
                2,
                "PostgreSQL 慢查询数（近 5 分钟）",
                [("sum(increase(pg_slow_queries_total[5m]))", "慢查询数")],
                "short",
                description="单次执行 >500ms 的语句数（pg_stat_statements 采集）",
            ),
            _panel(
                3,
                "PostgreSQL 复制延迟（秒）",
                [("pg_replication_lag_seconds", "{{datname}}")],
                "s",
                description=">30s 告警；>300s 需要重建副本",
            ),
            _panel(
                4,
                "表膨胀 Top 10",
                [("topk(10, pg_table_bloat_ratio)", "{{datname}}.{{tablename}}")],
                "percentunit",
                description="pgstattuple 估算的死元组占比；>0.30 需 VACUUM",
            ),
            _panel(
                5,
                "数据库大小（字节）",
                [("pg_database_size_bytes", "{{datname}}")],
                "bytes",
                description="容量规划用；配合增长速率看磁盘",
            ),
            _panel(
                6,
                "Redis 内存使用（字节）",
                [("redis_memory_used_bytes", "已用"), ("redis_memory_max_bytes", "上限")],
                "bytes",
                description="used/max > 0.80 告警",
            ),
            _panel(
                7,
                "Redis 命中率",
                [
                    (
                        "sum(rate(redis_keyspace_hits_total[5m])) / "
                        "(sum(rate(redis_keyspace_hits_total[5m])) + sum(rate(redis_keyspace_misses_total[5m])))",
                        "命中率",
                    )
                ],
                "percentunit",
                description="<0.90 需排查 key 设计；<0.70 告警",
            ),
            _panel(
                8,
                "Redis 阻塞客户端数",
                [("redis_blocked_clients", "阻塞客户端")],
                "short",
                description=">10 持续 5 分钟告警（通常是慢命令或大 key）",
            ),
            _panel(
                9,
                "消息队列积压长度",
                [("msp_queue_backlog_depth", "{{queue}}")],
                "short",
                description="应用侧读取队列长度写入；>1000 预警，>10000 告警",
            ),
        ],
    )

    application = _dashboard(
        "msp-app",
        "MSP · 应用接口",
        "第 3 层：FastAPI 服务请求量 / 时延分位数 / 错误比例 / 慢接口 / 异步任务（应用 /metrics 端点）",
        [
            _panel(
                1,
                "请求量（req/s，按服务）",
                [("sum(rate(msp_http_requests_total[5m])) by (service)", "{{service}}")],
                "reqps",
                description="每个 FastAPI 服务一条线",
            ),
            _panel(
                2,
                "响应时间 P50 / P95 / P99",
                [
                    (
                        'histogram_quantile(0.50, sum by (le) (rate(msp_http_request_duration_seconds_bucket[5m])))',
                        "P50",
                    ),
                    (
                        'histogram_quantile(0.95, sum by (le) (rate(msp_http_request_duration_seconds_bucket[5m])))',
                        "P95",
                    ),
                    (
                        'histogram_quantile(0.99, sum by (le) (rate(msp_http_request_duration_seconds_bucket[5m])))',
                        "P99",
                    ),
                ],
                "s",
                description="P95 > 1s 预警；P99 > 3s 告警",
            ),
            _panel(
                3,
                "4xx / 5xx 比例",
                [
                    (
                        'sum(rate(msp_http_requests_total{status_class="4xx"}[5m])) / '
                        'sum(rate(msp_http_requests_total[5m]))',
                        "4xx 比例",
                    ),
                    (
                        'sum(rate(msp_http_requests_total{status_class="5xx"}[5m])) / '
                        'sum(rate(msp_http_requests_total[5m]))',
                        "5xx 比例",
                    ),
                ],
                "percentunit",
                description="5xx 比例 >1% 告警；4xx 比例 >5% 多为上游或客户端问题",
            ),
            _panel(
                4,
                "Top 10 慢接口（P95 耗时）",
                [
                    (
                        "topk(10, histogram_quantile(0.95, sum by (route, le) "
                        "(rate(msp_http_request_duration_seconds_bucket[5m]))))",
                        "{{route}}",
                    )
                ],
                "s",
                description="route 标签是**路由模板**（不含个人数据、不含票据）",
            ),
            _panel(
                5,
                "异步任务成功率",
                [
                    (
                        'sum(rate(msp_async_task_total{result="success"}[5m])) / '
                        'sum(rate(msp_async_task_total[5m]))',
                        "成功率",
                    )
                ],
                "percentunit",
                description="<0.98 预警；<0.95 告警",
            ),
            _panel(
                6,
                "异步任务耗时 P95",
                [
                    (
                        "histogram_quantile(0.95, sum by (le) (rate(msp_async_task_duration_seconds_bucket[5m])))",
                        "P95",
                    )
                ],
                "s",
                description=">30s 预警",
            ),
        ],
    )

    business = _dashboard(
        "msp-business",
        "MSP · 业务概览",
        "第 4 层：登录 / 活动报名 / 商机流转 / AI 工具 / 复核队列 / 小程序前端报错（应用 /metrics 端点）",
        [
            _panel(
                1,
                "每小时登录数",
                [("sum(increase(msp_business_logins_total[1h]))", "登录数")],
                "short",
                description="按小时汇总（可按 result 拆分成功/失败）",
            ),
            _panel(
                2,
                "每小时活动报名数",
                [("sum(increase(msp_business_event_signups_total[1h]))", "报名数")],
                "short",
                description="活动运营口径",
            ),
            _panel(
                3,
                "每小时商机状态变更数",
                [
                    (
                        "sum(increase(msp_business_opportunity_status_changes_total[1h])) by (to_stage)",
                        "{{to_stage}}",
                    )
                ],
                "short",
                description="按目标阶段拆分；from_stage/to_stage 是枚举值，不是个人信息",
            ),
            _panel(
                4,
                "每小时 AI 工具调用数",
                [
                    (
                        "sum(increase(msp_business_ai_tool_calls_total[1h])) by (tool)",
                        "{{tool}}",
                    )
                ],
                "short",
                description="tool 是固定工具名（低基数）",
            ),
            _panel(
                5,
                "AI 复核队列积压",
                [("msp_business_ai_review_backlog", "{{queue}}")],
                "short",
                description=">50 预警；>200 告警（需要增派人手复核）",
            ),
            _panel(
                6,
                "小程序前端报错数（每小时）",
                [
                    (
                        "sum(increase(msp_business_miniapp_client_errors_total[1h])) by (platform)",
                        "{{platform}}",
                    )
                ],
                "short",
                description="按平台拆分；error_code 是错误码枚举，不是个人信息",
            ),
        ],
    )

    return {
        "dashboard_infrastructure.json": infra,
        "dashboard_database_cache.json": middleware,
        "dashboard_application.json": application,
        "dashboard_business.json": business,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成 Grafana 看板 JSON")
    parser.add_argument(
        "--check",
        action="store_true",
        help="只校验已生成的 JSON 与本脚本的输出是否一致（CI 用）",
    )
    args = parser.parse_args(argv)

    dashboards = build_dashboards()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    mismatches = []
    for filename, dashboard in dashboards.items():
        path = OUTPUT_DIR / filename
        payload = json.dumps(dashboard, ensure_ascii=False, indent=2, sort_keys=False) + "\n"
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != payload:
                mismatches.append(filename)
        else:
            path.write_text(payload, encoding="utf-8")
            print(f"已生成 {path.relative_to(REPO_ROOT)}")

    if args.check:
        if mismatches:
            print("以下看板 JSON 与脚本输出不一致：", ", ".join(mismatches))
            return 1
        print("看板 JSON 与 scripts/build_dashboards.py 的输出一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
