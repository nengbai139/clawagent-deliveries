#!/usr/bin/env python3
"""变异测试：对 reference/solution/ 注入确定性变异，运行判分测试并生成报告。

报告：reports/mutation/report.md
规则：每条变异独立复制参考解到临时目录，应用单点文本变异后以
EMR_SOLUTION_MODULE 指向变异包运行核心判分测试（-x 快速失败）；
任一条判分测试失败 ⇒ 该变异被检出（killed）。变异得分 < 70% 时非零退出。
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOLUTION_SRC = ROOT / "reference" / "solution"
CORE_TESTS = [
    "task/tests/test_query_path.py",
    "task/tests/test_cache_layer.py",
    "task/tests/test_api.py",
    "task/tests/test_perf.py",
    "task/tests/test_config.py",
]
SCORE_THRESHOLD = 70.0

# (编号, 变异算子, 文件, old, new, 说明)
MUTANTS: list[tuple[str, str, str, str, str, str]] = [
    (
        "M01",
        "算术运算符替换",
        "query_path.py",
        "obs_count = obs_count + 1, ",
        "obs_count = obs_count, ",
        "写入观测时不递增 obs_count",
    ),
    (
        "M02",
        "条件分支替换",
        "query_path.py",
        "WHEN last_obs_ts IS NULL OR last_obs_ts < :ts THEN :ts ",
        "WHEN last_obs_ts IS NULL OR last_obs_ts < :ts THEN last_obs_ts ",
        "last_obs_ts 永不前移",
    ),
    (
        "M03",
        "排序方向反转",
        "query_path.py",
        "ORDER BY observed_at DESC, id DESC LIMIT :limit",
        "ORDER BY observed_at ASC, id DESC LIMIT :limit",
        "最近观测返回最旧而非最新",
    ),
    (
        "M04",
        "算术运算符替换",
        "query_path.py",
        "obs_count = (SELECT COUNT(*) FROM observations o WHERE o.patient_id = patients.id),",
        "obs_count = (SELECT COUNT(*) + 1 FROM observations o WHERE o.patient_id = patients.id),",
        "全量重算摘要多算 1 条",
    ),
    (
        "M05",
        "步长边界替换",
        "query_path.py",
        "for start in range(0, len(unique_ids), chunk_size):",
        "for start in range(0, len(unique_ids), chunk_size + 1):",
        "分块步长偏大导致分块数/参数上界错误",
    ),
    (
        "M06",
        "常量替换",
        "query_path.py",
        "if chunk_size is None:\n        chunk_size = load_settings().batch_chunk_size",
        "if chunk_size is None:\n        chunk_size = 1",
        "默认批量分块退化为逐条查询(N+1)",
    ),
    (
        "M07",
        "边界加一",
        "query_path.py",
        '{"pid": patient_id, "limit": recent_limit},',
        '{"pid": patient_id, "limit": recent_limit + 1},',
        "最近观测条数越界",
    ),
    (
        "M08",
        "返回值替换",
        "query_path.py",
        '        {"pid": patient_id, "ts": observed_at},\n    )\n    return get_patient_summary(conn, patient_id)',
        '        {"pid": patient_id, "ts": observed_at},\n    )\n    return None',
        "record_observation 不返回更新后的摘要",
    ),
    (
        "M09",
        "比较运算符替换",
        "cache_layer.py",
        "if expires_at <= self._clock():",
        "if expires_at < self._clock():",
        "TTL 恰好到期时仍命中",
    ),
    (
        "M10",
        "语句删除",
        "cache_layer.py",
        "self.hits += 1",
        "pass",
        "命中计数不自增",
    ),
    (
        "M11",
        "过期时间替换",
        "cache_layer.py",
        "self._entries[key] = (self._clock() + self.ttl_seconds, value)",
        "self._entries[key] = (self._clock(), value)",
        "写入即过期",
    ),
    (
        "M12",
        "LRU 淘汰方向反转",
        "cache_layer.py",
        "self._entries.popitem(last=False)",
        "self._entries.popitem(last=True)",
        "淘汰最新项而非最久未用项",
    ),
    (
        "M13",
        "比较运算符替换",
        "cache_layer.py",
        "if self.ttl_seconds <= 0 or self.max_entries <= 0:",
        "if self.ttl_seconds < 0 or self.max_entries <= 0:",
        "TTL=0 时关闭缓存配置失效",
    ),
    (
        "M14",
        "语句删除",
        "cache_layer.py",
        "self._entries.pop(key, None)",
        "pass",
        "invalidate 不删除缓存项",
    ),
    (
        "M15",
        "语句删除",
        "cache_layer.py",
        "self._entries.move_to_end(key)\n        self.hits += 1",
        "self.hits += 1",
        "命中时不刷新 LRU 顺序",
    ),
    (
        "M16",
        "语句删除",
        "api.py",
        "cache.set(key, summary)",
        "pass",
        "摘要查询不回填缓存",
    ),
    (
        "M17",
        "语句删除",
        "api.py",
        "cache.invalidate(_summary_key(payload.patient_id))",
        "pass",
        "写入后不失效摘要缓存",
    ),
    (
        "M18",
        "异常分支替换",
        "api.py",
        'raise HTTPException(status_code=404, detail="patient_not_found")\n        cache.set(key, summary)',
        'return None\n        cache.set(key, summary)',
        "未知患者返回 200 而非 404",
    ),
    (
        "M19",
        "状态码替换",
        "api.py",
        'status_code=201,\n            content={"status": "recorded", "summary": summary},',
        'status_code=200,\n            content={"status": "recorded", "summary": summary},',
        "创建观测返回 200 而非 201",
    ),
    (
        "M20",
        "键名偏移替换",
        "api.py",
        "items = {str(pid): row for pid, row in rows.items()}",
        "items = {str(pid + 1): row for pid, row in rows.items()}",
        "批量结果 id 键偏移",
    ),
    (
        "M21",
        "漏项列表清空",
        "api.py",
        "missing = [pid for pid in requested if pid not in rows]",
        "missing = []",
        "不返回缺失 patient_id",
    ),
    (
        "M22",
        "缓存键冲突",
        "api.py",
        'return f"patient:{patient_id}:detail"',
        'return f"patient:{patient_id}:summary"',
        "详情端点复用摘要缓存键",
    ),
]


def _apply_mutation(path: Path, old: str, new: str) -> int:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"mutation anchor not unique in {path.name}: count={count} old={old!r}")
    line = text[: text.index(old)].count("\n") + 1
    path.write_text(text.replace(old, new), encoding="utf-8")
    return line


def run_mutant(mutant: tuple[str, str, str, str, str, str]) -> dict:
    mid, operator, filename, old, new, description = mutant
    with tempfile.TemporaryDirectory(prefix=f"mt_{mid}_") as tmp:
        pkg_dir = Path(tmp) / "mut_solution"
        shutil.copytree(SOLUTION_SRC, pkg_dir)
        line = _apply_mutation(pkg_dir / filename, old, new)
        env = os.environ.copy()
        env["EMR_SOLUTION_MODULE"] = "mut_solution"
        existing_pythonpath = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = os.pathsep.join(
            [str(ROOT), tmp] + ([existing_pythonpath] if existing_pythonpath else [])
        )
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            *CORE_TESTS,
            "-q",
            "-x",
            "--no-header",
            "-p",
            "no:cacheprovider",
        ]
        proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
        combined = (proc.stdout + proc.stderr).strip()
        killed = proc.returncode != 0
        first_failure = ""
        for line_text in combined.splitlines():
            if line_text.startswith("FAILED ") or "failed" in line_text.lower():
                first_failure = line_text.strip()
                break
        return {
            "id": mid,
            "operator": operator,
            "file": f"reference/solution/{filename}",
            "line": line,
            "description": description,
            "killed": killed,
            "returncode": proc.returncode,
            "evidence": first_failure or (combined.splitlines()[-1] if combined else ""),
        }


def render_report(results: list[dict]) -> str:
    total = len(results)
    killed = sum(1 for r in results if r["killed"])
    survived = total - killed
    score = killed / total * 100.0 if total else 0.0

    by_operator: dict[str, dict[str, int]] = {}
    for r in results:
        bucket = by_operator.setdefault(r["operator"], {"detected": 0, "undetected": 0})
        if r["killed"]:
            bucket["detected"] += 1
        else:
            bucket["undetected"] += 1

    lines = [
        "# 变异测试报告",
        "",
        f"- 生成时间（UTC）：{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}",
        f"- 命令：`.venv/bin/python scripts/mutation_check.py | tee reports/mutation/mutation.log`",
        f"- 环境：Python {platform.python_version()} / {platform.platform()}",
        f"- 被测代码：`reference/solution/`（{len(list(SOLUTION_SRC.glob('*.py')))} 个文件）",
        "- 判分测试集："
        + "、".join(f"`{t}`" for t in CORE_TESTS)
        + "（`-x` 快速失败）",
        f"- 变异总数：{total}；检出（killed）：{killed}/{total}；未检出（survived）：{survived}",
        f"- **变异得分：{score:.1f}%**（阈值 ≥ {SCORE_THRESHOLD:.0f}%）",
        "",
        "## 按变异算子汇总",
        "",
        "| 变异算子 | 检出 | 未检出 | 得分 |",
        "|---|---:|---:|---:|",
    ]
    for operator, stats in sorted(by_operator.items()):
        op_total = stats["detected"] + stats["undetected"]
        op_score = stats["detected"] / op_total * 100.0
        lines.append(
            f"| {operator} | {stats['detected']} | {stats['undetected']} | {op_score:.1f}% |"
        )
    lines.extend(
        [
            "",
            "## 逐条变异明细",
            "",
            "| 编号 | 变异算子 | 注入点 | 检出 | 未检出 | 得分 | 说明 | 触发测试 |",
            "|---|---|---|---:|---:|---:|---|---|",
        ]
    )
    for r in results:
        lines.append(
            f"| {r['id']} | {r['operator']} | `{r['file']}:{r['line']}` | "
            f"{'yes' if r['killed'] else 'no'} | {'no' if r['killed'] else 'yes'} | "
            f"{'100%' if r['killed'] else '0%'} | {r['description']} | "
            f"`{r['evidence'][:120]}` |"
        )
    if survived:
        lines.extend(["", "## 未检出变异说明", ""])
        for r in results:
            if not r["killed"]:
                lines.append(
                    f"- {r['id']} `{r['file']}:{r['line']}` {r['description']}："
                    "现有判分测试未覆盖该行为，需补测试或复核是否为等价变异。"
                )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    results: list[dict] = []
    for mutant in MUTANTS:
        result = run_mutant(mutant)
        results.append(result)
        print(
            f"{result['id']} {result['operator']:<10} {result['file']}:{result['line']} "
            f"{'KILLED' if result['killed'] else 'SURVIVED'} {result['evidence'][:100]}"
        )

    total = len(results)
    killed = sum(1 for r in results if r["killed"])
    score = killed / total * 100.0 if total else 0.0
    report = render_report(results)
    out_dir = ROOT / "reports" / "mutation"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.md").write_text(report, encoding="utf-8")
    (out_dir / "report.json").write_text(
        json.dumps(
            {
                "timestamp_utc": started,
                "python": platform.python_version(),
                "platform": platform.platform(),
                "total": total,
                "killed": killed,
                "survived": total - killed,
                "score_percent": round(score, 2),
                "threshold_percent": SCORE_THRESHOLD,
                "mutants": results,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        f"Mutation score: {killed}/{total} = {score:.1f}% "
        f"(threshold {SCORE_THRESHOLD:.0f}%) -> {'PASS' if score >= SCORE_THRESHOLD else 'FAIL'}"
    )
    return 0 if score >= SCORE_THRESHOLD else 1


if __name__ == "__main__":
    raise SystemExit(main())
