#!/usr/bin/env python3
"""生成**虚构流量**的监控时序数据（用于看板截图与离线复核）。

⚠️ **全部为虚构数据**：随机数种子固定（可复现），不含任何真实个人信息、
   企业信息或客户名称；数值只是「让曲线看起来像生产环境」的占位。

产物：`ops/monitoring/artifacts/fake_traffic.json`
用法：
    python3 scripts/generate_fake_traffic.py [--minutes 120] [--out <路径>]
"""

from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_DIR = REPO_ROOT / "ops" / "monitoring" / "grafana" / "dashboards"
DEFAULT_OUT = REPO_ROOT / "ops" / "monitoring" / "artifacts" / "fake_traffic.json"

SEED = 20261221  # 固定种子 ⇒ 每次生成的曲线完全一致（截图可复现）

# 面板 **unit** → 数值类型（量纲必须与看板一致，否则截图的 Y 轴会离谱）
KIND_BY_UNIT = {
    "percentunit": "ratio",
    "bytes": "bytes",
    "Bps": "bytes_rate",
    "s": "seconds",
    "reqps": "count",
    "short": "count",
}

# 面板标题关键词 → 基准值（按 unit 分组；先匹配到的先生效）
BASE_VALUES = {
    "percentunit": [
        ("CPU", 0.42),
        ("内存", 0.58),
        ("磁盘", 0.63),
        ("inode", 0.21),
        ("命中率", 0.945),
        ("成功率", 0.987),
        ("4xx", 0.012),
        ("5xx", 0.002),
        ("膨胀", 0.27),
    ],
    "bytes": [
        ("数据库大小", 8.6e9),
        ("内存", 4.2e8),
    ],
    "Bps": [
        ("流量", 5.2e6),
    ],
    "s": [
        ("延迟", 1.8),
        ("耗时", 0.28),
    ],
    "reqps": [
        ("请求量", 42.0),
    ],
    "short": [
        ("复核", 30.0),
        ("连接数", 38.0),
        ("慢查询", 9.0),
        ("阻塞", 1.0),
        ("积压", 120.0),
        ("登录数", 63.0),
        ("报名数", 18.0),
        ("商机", 25.0),
        ("AI 工具", 34.0),
        ("报错", 6.0),
        ("负载", 1.2),
    ],
}

DEFAULT_BASE = {
    "percentunit": 0.5,
    "bytes": 1.0e9,
    "Bps": 1.0e6,
    "s": 0.5,
    "reqps": 10.0,
    "short": 20.0,
}


def _profile_for(title: str, unit: str) -> tuple[str, float]:
    """按看板 unit 定量纲，按标题定基准值。"""
    kind = KIND_BY_UNIT.get(unit, "count")
    base = DEFAULT_BASE.get(unit, 20.0)
    for keyword, value in BASE_VALUES.get(unit, []):
        if keyword.lower() in title.lower():
            base = value
            break
    return kind, base


def _series(name: str, kind: str, base: float, points: int, rng: random.Random) -> list[float]:
    values: list[float] = []
    current = base
    for index in range(points):
        # 日内波动 + 随机噪声（看起来像一天的业务曲线）
        wave = 1.0 + 0.18 * math.sin((index / max(points - 1, 1)) * 2 * math.pi)
        noise = rng.uniform(-0.12, 0.12)
        current = max(0.0, current * (0.985 + rng.uniform(0.0, 0.03)))
        value = current * wave * (1.0 + noise)
        if kind == "ratio":
            value = min(0.999, max(0.001, value))
        elif kind == "count":
            value = max(0.0, round(value))
        elif kind == "bytes":
            value = max(0.0, value)
        elif kind == "bytes_rate":
            value = max(0.0, value)
        elif kind == "seconds":
            value = max(0.001, value)
        values.append(round(value, 4))
    return values


def _display_path(path: Path) -> str:
    """仓库内的路径显示成相对路径；仓库外（临时目录）显示绝对路径。"""
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成虚构流量时序数据")
    parser.add_argument("--minutes", type=int, default=120, help="时间点数量（默认 120）")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)

    rng = random.Random(SEED)
    payload = {
        "generated_by": "scripts/generate_fake_traffic.py",
        "seed": SEED,
        "note": "全部为虚构数据，仅用于看板截图与离线复核；不含任何真实个人信息",
        "points": args.minutes,
        "panels": {},
    }

    for path in sorted(DASHBOARD_DIR.glob("*.json")):
        dashboard = json.loads(path.read_text(encoding="utf-8"))
        panels_payload = []
        for panel in dashboard.get("panels", []):
            unit = panel.get("fieldConfig", {}).get("defaults", {}).get("unit", "short")
            kind, base = _profile_for(panel.get("title", ""), unit)
            targets = panel.get("targets", [])
            series = []
            for index, target in enumerate(targets):
                legend = target.get("legendFormat") or target.get("refId") or f"series{index}"
                series.append(
                    {
                        "name": legend,
                        "values": _series(legend, kind, base, args.minutes, rng),
                    }
                )
            if not series:
                series.append({"name": "value", "values": _series("value", kind, base, args.minutes, rng)})
            panels_payload.append(
                {
                    "id": panel.get("id"),
                    "title": panel.get("title"),
                    "unit": panel.get("fieldConfig", {}).get("defaults", {}).get("unit", "short"),
                    "exprs": [target.get("expr", "") for target in targets],
                    "series": series,
                }
            )
        payload["panels"][dashboard["uid"]] = {
            "title": dashboard.get("title"),
            "file": path.name,
            "panels": panels_payload,
        }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"已生成虚构流量数据：{_display_path(args.out)}")
    print(f"面板数：{sum(len(v['panels']) for v in payload['panels'].values())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
