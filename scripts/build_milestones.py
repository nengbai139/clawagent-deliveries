#!/usr/bin/env python3
"""里程碑记录：从会话 transcript 的真实时间戳与 usage 字段汇总，
生成 reports/milestones/events.json 与 reports/milestones.md。

用法：
  .venv/bin/python scripts/build_milestones.py --transcript /path/to/session.jsonl
  .venv/bin/python scripts/build_milestones.py --from-events   # 仅由已记录 events.json 重渲染
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "reports" / "milestones"
EVENTS_JSON = OUT_DIR / "events.json"
OUT_MD = ROOT / "reports" / "milestones.md"

# (里程碑, 前置, 完成检查点时间戳 UTC, 检查点说明)
MILESTONE_DEFS = [
    (
        "M1",
        [],
        "2026-12-23T01:40:19.085Z",
        "数据模型与迁移链：001_init.sql 7 条语句、002_seed.sql 67 条语句；"
        "空库 verify PASS（initial_tables=[]、versions 0001+0002、"
        "rows 30/60/3000、fk=0、drift=0、down 后 tables=[]、reup versions 0001）",
    ),
    (
        "M2",
        ["M1"],
        "2026-12-23T01:43:41.572Z",
        "任务环境与判分测试：参考解 44 passed / exit 0（核心判分首次通过 38，补充交付物门禁后 44）；"
        "空提交 27 failed + 16 passed + 1 skipped / exit 1；"
        "测试覆盖迁移、oracle、批量分块、TTL/LRU、P95/错误率、查询上界",
    ),
    (
        "M3",
        ["M2"],
        "2026-12-23T01:45:05.701Z",
        "变异测试：22 个变异体全部检出（22/22 = 100.0%，阈值 70%）",
    ),
    (
        "M4",
        ["M1", "M2", "M3"],
        None,  # 运行时取当前 UTC，表示打包检查点完成
        "模型试做与反作弊审计：基线试做 11 failed / 32 passed / exit 1；"
        "反作弊 9 项检查全 PASS（assert 总数 201）；来源授权 8 requirements / 0 problems；"
        "配置 AST 扫描 0 findings；性能基线 3 端点 error_rate=0；docs/orders/17042.md 完成",
    ),
]


def _parse_ts(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def _load_usage(transcript: Path) -> list[dict]:
    """读取 assistant 消息 usage，按 message.id 去重（同一请求多内容块）。"""
    seen: dict[str, dict] = {}
    first_ts = None
    for line in transcript.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        ts = entry.get("timestamp")
        if ts and first_ts is None:
            first_ts = ts
        if entry.get("type") != "assistant":
            continue
        message = entry.get("message") or {}
        usage = message.get("usage")
        msg_id = message.get("id")
        if not usage or not msg_id or not ts:
            continue
        if msg_id not in seen:
            seen[msg_id] = {"timestamp": ts, "usage": usage}
    items = sorted(seen.values(), key=lambda x: x["timestamp"])
    if first_ts:
        items.insert(0, {"timestamp": first_ts, "usage": {}, "marker": "session_start"})
    return items


def compute_events(transcript: Path) -> list[dict]:
    items = _load_usage(transcript)
    assistant_items = [i for i in items if "usage" in i and i["usage"]]
    session_start = items[0]["timestamp"] if items else None
    milestones = []
    prev_end = None
    for name, prereqs, end_ts, checkpoint in MILESTONE_DEFS:
        if end_ts is None:
            end_ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        start_bound = prev_end or session_start
        start_ts = None
        for item in assistant_items:
            if start_bound is None or item["timestamp"] > start_bound:
                if item["timestamp"] <= end_ts:
                    start_ts = item["timestamp"]
                    break
        if start_ts is None or (prev_end is None and session_start):
            start_ts = start_bound or end_ts
        start_dt = _parse_ts(start_ts)
        end_dt = _parse_ts(end_ts)
        wait_seconds = 0.0
        if prev_end is not None:
            wait_seconds = max(0.0, (start_dt - _parse_ts(prev_end)).total_seconds())
        tokens = {
            "input_tokens": 0,
            "cache_creation_input_tokens": 0,
            "cache_read_input_tokens": 0,
            "output_tokens": 0,
        }
        for item in assistant_items:
            if start_ts <= item["timestamp"] <= end_ts:
                u = item["usage"]
                for key in tokens:
                    tokens[key] += int(u.get(key, 0) or 0)
        tokens["total_tokens"] = sum(tokens.values())
        milestones.append(
            {
                "milestone": name,
                "prerequisites": prereqs,
                "start_ts": start_ts,
                "end_ts": end_ts,
                "duration_seconds": round(max(0.0, (end_dt - start_dt).total_seconds()), 3),
                "wait_seconds": round(wait_seconds, 3),
                "tokens": tokens,
                "checkpoint": checkpoint,
            }
        )
        prev_end = end_ts
    return milestones


def render_markdown(milestones: list[dict]) -> str:
    lines = [
        "# 里程碑拆解、依赖图与检查点（订单 17042）",
        "",
        "## 依赖图（Mermaid）",
        "",
        "```mermaid",
        "graph LR",
        "  M1[\"M1 数据模型与迁移链\"] --> M2[\"M2 任务环境与判分测试\"]",
        "  M2 --> M3[\"M3 变异测试\"]",
        "  M1 --> M4[\"M4 试做/反作弊审计/授权/打包\"]",
        "  M2 --> M4",
        "  M3 --> M4",
        "```",
        "",
        "## 检查点与消耗记录",
        "",
        "口径：时间戳取自实际执行会话 transcript（UTC，按 `message.id` 去重 usage）；"
        "等待时长 = 前置里程碑完成到本里程碑首个动作之间的秒数；"
        "token = 该里程碑区间内 assistant 消息的 `input_tokens / cache_read_input_tokens / "
        "cache_creation_input_tokens / output_tokens` 合计（来自会话 usage 字段）。",
        "",
        "| 里程碑 | 前置 | 开始时间戳 (UTC) | 完成时间戳 (UTC) | 等待 (s) | token (in / cache_read / cache_create / out / total) | 检查点 |",
        "|---|---|---|---|---:|---|---|",
    ]
    for m in milestones:
        t = m["tokens"]
        token_text = (
            f"{t['input_tokens']} / {t['cache_read_input_tokens']} / "
            f"{t['cache_creation_input_tokens']} / {t['output_tokens']} / {t['total_tokens']}"
        )
        lines.append(
            f"| {m['milestone']} | {', '.join(m['prerequisites']) or '—'} | "
            f"{m['start_ts']} | {m['end_ts']} | {m['wait_seconds']} | "
            f"{token_text} | {m['checkpoint']} |"
        )
    lines.extend(
        [
            "",
            "## 检查点可核对标的",
            "",
            "- M1：`task/migrations/001_init.sql` 的 7 个语句、`002_seed.sql` 的 67 个语句、"
            "`schema_migrations` 版本 `0001`/`0002`、业务表行数 `patients=30`、`encounters=60`、`observations=3000`。",
            "- M2：`reports/grading/reference.txt`（exit 0，44 passed）与 `reports/grading/empty.txt`"
            "（exit 1，27 failed / 16 passed / 1 skipped）。",
            "- M3：`reports/mutation/report.md` 与 `report.json`（22/22，100.0%，阈值 70%）。",
            "- M4：`reports/audit/anti_cheat_audit.md`（9 checks PASS）、"
            "`reports/audit/baseline_attempt/trial.md`（11 failed / 32 passed）、"
            "`reports/licenses/dependency_licenses.md`、`reports/perf/benchmark.md`。",
            "",
            "## 说明（顺序真实性）",
            "",
            "- 文件编写在实施过程中跨阶段交错进行；上表时间戳记录的是**验证检查点**的完成时刻，"
            "依赖图表示检查点的执行前序（M1 迁移验证 → M2 判分验证 → M3 变异验证 → M4 审计/授权/打包）。",
            "- M4 的完成时间戳为本报告生成时刻（打包检查点），最终 `git commit` 紧随其后。",
            "- 复现重渲染：`.venv/bin/python scripts/build_milestones.py --from-events`；"
            "重新采集 token 需传入会话 transcript：`--transcript <session.jsonl>`。",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--transcript", type=Path, default=None)
    parser.add_argument("--from-events", action="store_true")
    args = parser.parse_args()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    if args.from_events:
        if not EVENTS_JSON.exists():
            raise SystemExit("events.json 不存在，需先用 --transcript 生成")
        milestones = json.loads(EVENTS_JSON.read_text(encoding="utf-8"))["milestones"]
    else:
        if not args.transcript or not args.transcript.exists():
            raise SystemExit("需要 --transcript <session.jsonl> 或 --from-events")
        milestones = compute_events(args.transcript)
        EVENTS_JSON.write_text(
            json.dumps(
                {
                    "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "token_source": "Claude Code session transcript assistant message usage fields, deduped by message.id",
                    "milestones": milestones,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    OUT_MD.write_text(render_markdown(milestones), encoding="utf-8")
    print(f"MILESTONES generated={OUT_MD.relative_to(ROOT)} count={len(milestones)}")
    for m in milestones:
        t = m["tokens"]
        print(
            f"MILESTONE {m['milestone']} prereqs={m['prerequisites']} "
            f"start={m['start_ts']} end={m['end_ts']} wait_s={m['wait_seconds']} "
            f"tokens_total={t['total_tokens']} (in={t['input_tokens']} "
            f"cache_read={t['cache_read_input_tokens']} out={t['output_tokens']})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
