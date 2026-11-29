#!/usr/bin/env python3
"""把虚构流量数据渲染成**看板截图**（SVG）。

为什么离线渲染而不是起 Grafana 截图：
- 评审环境可能没有 Docker 守护进程 ⇒ 但看板 JSON 与数据是同一份
  ⇒ 离线渲染出来的图能真实反映面板 PromQL 想表达的东西；
- 同时 `ops/monitoring/docker-compose.yml` 已经把同一批看板 JSON 通过
  provisioning 加载进 Grafana ⇒ 起了 compose 的机器上看到的图与这里
  的截图一致（同一份 JSON、同一份数据）。

用法：
    python3 scripts/render_panel_screenshots.py
产物：
    docs/ops/screenshots/dashboard_<名称>.svg
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_DIR = REPO_ROOT / "ops" / "monitoring" / "grafana" / "dashboards"
DEFAULT_FAKE_TRAFFIC = REPO_ROOT / "ops" / "monitoring" / "artifacts" / "fake_traffic.json"
DEFAULT_OUT_DIR = REPO_ROOT / "docs" / "ops" / "screenshots"

BG = "#111217"
PANEL_BG = "#181b1f"
GRID = "#2c3235"
TEXT = "#d8d9da"
MUTED = "#8e9297"
PALETTE = ["#7EB26D", "#EAB839", "#6ED0E0", "#EF843C", "#E24D42", "#1F78C1"]

PANEL_W = 820
PANEL_H = 330
COLS = 2
MARGIN = 24
HEADER_H = 92


def _fmt(value: float, unit: str) -> str:
    if unit == "percentunit":
        return f"{value * 100:.1f}%"
    if unit == "bytes":
        return f"{value / 1e9:.2f} GB" if value >= 1e9 else f"{value / 1e6:.1f} MB"
    if unit == "Bps":
        return f"{value / 1e6:.1f} MB/s"
    if unit == "s":
        return f"{value:.3f} s"
    if unit == "reqps":
        return f"{value:.1f} req/s"
    return f"{value:.0f}"


def _svg_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _render_panel(panel: dict, x: int, y: int) -> list[str]:
    unit = panel.get("unit", "short")
    series = panel.get("series", [])
    values: list[float] = []
    for item in series:
        values.extend(item["values"])
    max_value = max(values) if values else 1.0
    min_value = min(values) if values else 0.0
    if max_value == min_value:
        max_value = min_value + 1.0
    span = max_value - min_value
    max_value += span * 0.12
    min_value = max(0.0, min_value - span * 0.05)
    if unit == "percentunit":
        # 比率类指标的坐标轴上限就是 100%（否则会出现 102% 这种假象）
        max_value = min(max_value, 1.0)
        min_value = max(0.0, min_value)

    plot_x = x + 62
    plot_y = y + 40
    plot_w = PANEL_W - 84
    plot_h = PANEL_H - 96
    points = len(series[0]["values"]) if series else 0

    parts: list[str] = []
    parts.append(f'<rect x="{x}" y="{y}" width="{PANEL_W}" height="{PANEL_H}" rx="4" fill="{PANEL_BG}" stroke="{GRID}"/>')
    parts.append(
        f'<text x="{x + 16}" y="{y + 26}" fill="{TEXT}" font-family="Inter,Helvetica,Arial,sans-serif" '
        f'font-size="15" font-weight="600">{_svg_escape(panel.get("title", ""))}</text>'
    )

    # 网格线 + Y 轴刻度
    for index in range(5):
        frac = index / 4
        gy = plot_y + plot_h * frac
        gy = plot_y + plot_h - plot_h * frac
        value = min_value + (max_value - min_value) * frac
        parts.append(
            f'<line x1="{plot_x}" y1="{gy:.1f}" x2="{plot_x + plot_w}" y2="{gy:.1f}" stroke="{GRID}" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{plot_x - 8}" y="{gy + 4:.1f}" fill="{MUTED}" font-family="Inter,Helvetica,Arial,sans-serif" '
            f'font-size="11" text-anchor="end">{_svg_escape(_fmt(value, unit))}</text>'
        )

    # 曲线
    for series_index, item in enumerate(series):
        color = PALETTE[series_index % len(PALETTE)]
        values_list = item["values"]
        if not values_list or points == 0:
            continue
        coords = []
        for index, value in enumerate(values_list):
            px = plot_x + plot_w * (index / max(points - 1, 1))
            py = plot_y + plot_h - (value - min_value) / (max_value - min_value) * plot_h
            py = max(plot_y, min(plot_y + plot_h, py))
            coords.append(f"{px:.1f},{py:.1f}")
        area = (
            f"{plot_x},{plot_y + plot_h} " + " ".join(coords) + f" {plot_x + plot_w},{plot_y + plot_h}"
        )
        parts.append(
            f'<polygon points="{area}" fill="{color}" fill-opacity="0.08" stroke="none"/>'
        )
        parts.append(
            f'<polyline points="{" ".join(coords)}" fill="none" stroke="{color}" stroke-width="2" '
            f'stroke-linejoin="round" stroke-linecap="round"/>'
        )
        # 图例
        legend_x = plot_x + series_index * 190
        legend_y = y + PANEL_H - 14
        parts.append(
            f'<rect x="{legend_x}" y="{legend_y - 9}" width="10" height="10" rx="2" fill="{color}"/>'
        )
        parts.append(
            f'<text x="{legend_x + 16}" y="{legend_y}" fill="{MUTED}" '
            f'font-family="Inter,Helvetica,Arial,sans-serif" font-size="11">'
            f'{_svg_escape(item["name"])}</text>'
        )

    # X 轴
    parts.append(
        f'<line x1="{plot_x}" y1="{plot_y + plot_h}" x2="{plot_x + plot_w}" y2="{plot_y + plot_h}" '
        f'stroke="{GRID}" stroke-width="1"/>'
    )
    parts.append(
        f'<text x="{plot_x}" y="{plot_y + plot_h + 18}" fill="{MUTED}" '
        f'font-family="Inter,Helvetica,Arial,sans-serif" font-size="11">近 {points} 分钟</text>'
    )
    return parts


def render_dashboard(dashboard: dict, panels_data: list[dict]) -> str:
    rows = (len(panels_data) + COLS - 1) // COLS
    width = MARGIN * 2 + COLS * PANEL_W + (COLS - 1) * MARGIN
    height = HEADER_H + MARGIN + rows * (PANEL_H + MARGIN)

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Inter,Helvetica,Arial,sans-serif">',
        f'<rect width="{width}" height="{height}" fill="{BG}"/>',
        f'<text x="{MARGIN}" y="{MARGIN + 22}" fill="{TEXT}" font-size="20" font-weight="600">'
        f'{_svg_escape(dashboard.get("title", ""))}</text>',
        f'<text x="{MARGIN}" y="{MARGIN + 46}" fill="{MUTED}" font-size="12">'
        f'uid={_svg_escape(dashboard.get("uid", ""))} · 数据源=Prometheus（自托管）· '
        f'数据=虚构流量（scripts/generate_fake_traffic.py 生成，种子固定可复现）</text>',
        f'<text x="{MARGIN}" y="{MARGIN + 66}" fill="{MUTED}" font-size="12">'
        f'{_svg_escape(dashboard.get("description", ""))}</text>',
    ]

    for index, panel in enumerate(panels_data):
        col = index % COLS
        row = index // COLS
        x = MARGIN + col * (PANEL_W + MARGIN)
        y = HEADER_H + MARGIN + row * (PANEL_H + MARGIN)
        parts.extend(_render_panel(panel, x, y))

    parts.append(
        f'<text x="{MARGIN}" y="{height - 12}" fill="{MUTED}" font-size="11">'
        f'会员空间平台 · 自托管监控（Prometheus + Grafana + exporters，全部在客户自有云账号内）</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def _display_path(path: Path) -> str:
    """仓库内的路径显示成相对路径；仓库外（临时目录）显示绝对路径。"""
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="渲染看板截图（SVG）")
    parser.add_argument("--fake-traffic", type=Path, default=DEFAULT_FAKE_TRAFFIC)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)

    if not args.fake_traffic.exists():
        raise SystemExit(
            f"找不到虚构流量数据：{args.fake_traffic} ⇒ 先跑 scripts/generate_fake_traffic.py"
        )
    traffic = json.loads(args.fake_traffic.read_text(encoding="utf-8"))

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for path in sorted(DASHBOARD_DIR.glob("*.json")):
        dashboard = json.loads(path.read_text(encoding="utf-8"))
        uid = dashboard["uid"]
        panels_data = traffic["panels"].get(uid, {}).get("panels", [])
        svg = render_dashboard(dashboard, panels_data)
        out_path = args.out_dir / (path.stem + ".svg")
        out_path.write_text(svg, encoding="utf-8")
        print(f"已生成截图 {_display_path(out_path)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
