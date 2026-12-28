#!/usr/bin/env python3
"""调用 mutmut 执行变异测试，产出 mutation/report.md 与 mutation/summary.json。

验收约束：变异存活率 = survived / total 必须低于 15%。
"""

from __future__ import annotations

import importlib.metadata
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import REFERENCE, ROOT, build_env, ensure_database, fail, pass_  # noqa: E402

THRESHOLD = 0.15
MUTATION_DIR = ROOT / "mutation"
STATS_JSON = REFERENCE / "mutants" / "mutmut-cicd-stats.json"


def _mutmut_env() -> dict[str, str]:
    env = build_env()
    bin_dir = str(Path(sys.executable).resolve().parent)
    env["PATH"] = bin_dir + os.pathsep + env.get("PATH", "")
    return env


def _run_mutmut() -> subprocess.CompletedProcess:
    cmd = [sys.executable, "-m", "mutmut", "run"]
    return subprocess.run(
        cmd,
        cwd=str(REFERENCE),
        env=_mutmut_env(),
        capture_output=True,
        text=True,
    )


def _export_stats() -> subprocess.CompletedProcess:
    cmd = [sys.executable, "-m", "mutmut", "export-cicd-stats"]
    return subprocess.run(
        cmd,
        cwd=str(REFERENCE),
        env=_mutmut_env(),
        capture_output=True,
        text=True,
    )


def _list_survivors() -> list[str]:
    cmd = [sys.executable, "-m", "mutmut", "results"]
    result = subprocess.run(
        cmd,
        cwd=str(REFERENCE),
        env=_mutmut_env(),
        capture_output=True,
        text=True,
    )
    survivors: list[str] = []
    for line in (result.stdout or "").splitlines():
        stripped = line.strip()
        if stripped.endswith(": survived"):
            survivors.append(stripped.split(":", 1)[0].strip())
    return sorted(survivors)


def main() -> int:
    try:
        ensure_database()
    except Exception as exc:
        return fail(f"mutation_check: database not reachable: {exc}")

    run_result = _run_mutmut()
    if run_result.returncode != 0:
        tail = "\n".join(((run_result.stdout or "") + (run_result.stderr or "")).splitlines()[-15:])
        return fail(f"mutation_check: mutmut run failed (exit_code={run_result.returncode})\n{tail}")

    export_result = _export_stats()
    if export_result.returncode != 0 or not STATS_JSON.is_file():
        return fail(f"mutation_check: mutmut export-cicd-stats failed: {export_result.stderr}")

    stats = json.loads(STATS_JSON.read_text(encoding="utf-8"))
    killed = int(stats.get("killed", 0))
    survived = int(stats.get("survived", 0))
    timeout = int(stats.get("timeout", 0))
    suspicious = int(stats.get("suspicious", 0))
    no_tests = int(stats.get("no_tests", 0))
    skipped = int(stats.get("skipped", 0))
    total = int(stats.get("total", killed + survived + timeout + suspicious + no_tests + skipped))
    if total <= 0:
        return fail("mutation_check: total mutant count is 0")
    survival_rate = survived / total
    survivors = _list_survivors()
    tool_version = importlib.metadata.version("mutmut")
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    passed = survival_rate < THRESHOLD

    summary = {
        "tool": "mutmut",
        "tool_version": tool_version,
        "generated_at": timestamp,
        "targets": ["reference/app/ledger_svc.py", "reference/app/observe.py", "reference/app/config.py"],
        "total": total,
        "killed": killed,
        "survived": survived,
        "timeout": timeout,
        "suspicious": suspicious,
        "no_tests": no_tests,
        "skipped": skipped,
        "survival_rate": round(survival_rate, 4),
        "threshold": THRESHOLD,
        "passed": passed,
        "survivors": survivors,
    }
    MUTATION_DIR.mkdir(parents=True, exist_ok=True)
    (MUTATION_DIR / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    report_lines = [
        "# 变异测试报告（mutation/report.md）",
        "",
        f"- 工具：`mutmut {tool_version}`",
        f"- 生成时间（UTC）：`{timestamp}`",
        "- 变异目标：`reference/app/ledger_svc.py`、`reference/app/observe.py`、`reference/app/config.py`",
        "- 测试集合：`reference/tests/`（全部用例通过，见 `solution_check`）",
        f"- 总变异体数（total）：**{total}**",
        f"- 杀死数（killed）：**{killed}**",
        f"- 存活数（survived）：**{survived}**",
        f"- 超时 / 可疑 / 无测试：{timeout} / {suspicious} / {no_tests}",
        f"- 存活率：**{survival_rate * 100:.2f}%**（阈值 < {THRESHOLD * 100:.0f}%）⇒ "
        f"**{'PASS' if passed else 'FAIL'}**",
        "",
        "## 存活变异体清单",
        "",
    ]
    if survivors:
        report_lines.extend(f"- `{name}`" for name in survivors)
    else:
        report_lines.append("- （无）")
    report_lines.append("")
    (MUTATION_DIR / "report.md").write_text("\n".join(report_lines), encoding="utf-8")

    if not passed:
        return fail(
            f"mutation_check: survival rate {survival_rate * 100:.2f}% >= {THRESHOLD * 100:.0f}%"
        )
    return pass_(
        f"mutation_check: killed={killed}, total={total}, survived={survived}, "
        f"survival_rate={survival_rate * 100:.2f}% < 15%"
    )


if __name__ == "__main__":
    raise SystemExit(main())
