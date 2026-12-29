"""变异测试：对 reference_solution/src/ledger_service.py 注入 6 个算子
（删行、改布尔、改算术、删索引），要求杀死率 >= 80%，报告落盘 reports/。

执行方式：
    pytest test/mutation_test.py -v
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from conftest import PACKAGE_ROOT, checks

REFERENCE_LEDGER = PACKAGE_ROOT / "reference_solution" / "src" / "ledger_service.py"
REPORTS_DIR = PACKAGE_ROOT / "reports"
MIN_KILL_RATE = checks.MUTATION_MIN_KILL_RATE


def _remove_line(source: str, needle: str) -> str:
    lines = source.splitlines(keepends=True)
    hits = [idx for idx, line in enumerate(lines) if needle in line]
    if len(hits) != 1:
        raise AssertionError(f"变异模式应唯一命中一行，实际 {len(hits)} 行: {needle!r}")
    del lines[hits[0]]
    return "".join(lines)


def _replace_once(source: str, old: str, new: str) -> str:
    count = source.count(old)
    if count != 1:
        raise AssertionError(f"变异模式应唯一命中一次，实际 {count} 次: {old!r}")
    return source.replace(old, new, 1)


MUTANTS = [
    {
        "id": "M01",
        "operator": "delete-line",
        "operator_cn": "删行",
        "description": "删除 balance_service.apply_delta 调用（跨模块余额更新丢失）",
        "apply": lambda src: _remove_line(
            src, "balance_service.apply_delta(conn, account_no, period, delta)"
        ),
    },
    {
        "id": "M02",
        "operator": "delete-line",
        "operator_cn": "删行",
        "description": "删除 journal_service.post_journal_lines 调用（明细分录丢失）",
        "apply": lambda src: _remove_line(
            src, "journal_service.post_journal_lines(conn, entry_id=entry_id"
        ),
    },
    {
        "id": "M03",
        "operator": "boolean",
        "operator_cn": "改布尔",
        "description": "debit/credit 方向判断取反（余额符号反转）",
        "apply": lambda src: _replace_once(
            src, 'if direction == "debit"', 'if direction != "debit"'
        ),
    },
    {
        "id": "M04",
        "operator": "boolean",
        "operator_cn": "改布尔",
        "description": "唯一约束判断取反（PostingConflict 不再抛出）",
        "apply": lambda src: _replace_once(
            src, "if db.is_unique_violation(exc):", "if not db.is_unique_violation(exc):"
        ),
    },
    {
        "id": "M05",
        "operator": "arithmetic",
        "operator_cn": "改算术",
        "description": "credit 方向符号取反（else -amount_cents -> else amount_cents）",
        "apply": lambda src: _replace_once(
            src, "else -amount_cents", "else amount_cents"
        ),
    },
    {
        "id": "M06",
        "operator": "index",
        "operator_cn": "删索引",
        "description": "删除行元组下标 row[0]（int(row) 类型错误）",
        "apply": lambda src: _replace_once(src, "int(row[0])", "int(row)"),
    },
]


def _build_overlay(destination: Path, ledger_source: str | None = None) -> Path:
    target = destination
    shutil.copytree(PACKAGE_ROOT / "workspace", target, dirs_exist_ok=True)
    shutil.copytree(PACKAGE_ROOT / "reference_solution", target, dirs_exist_ok=True)
    if ledger_source is not None:
        (target / "src" / "ledger_service.py").write_text(ledger_source, encoding="utf-8")
    return target


def _run_candidate_tests(candidate_dir: Path) -> dict:
    env = os.environ.copy()
    env["B4FIN_SRC"] = str((candidate_dir / "src").resolve())
    env["B4FIN_ROOT"] = str(PACKAGE_ROOT)
    command = [
        sys.executable,
        "-m",
        "pytest",
        "test/concurrency_test.py",
        "-q",
        "-x",
        "--tb=short",
        "-p",
        "no:cacheprovider",
    ]
    proc = subprocess.run(
        command,
        cwd=str(PACKAGE_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    output = (proc.stdout or "") + (proc.stderr or "")
    return {
        "exit_code": proc.returncode,
        "passed": proc.returncode == 0,
        "output_tail": output.strip()[-600:],
    }


def test_mutation_six_operators_kill_rate_meets_eighty_percent(tmp_path):
    source = REFERENCE_LEDGER.read_text(encoding="utf-8")
    source_sha = hashlib.sha256(source.encode("utf-8")).hexdigest()

    control_dir = _build_overlay(tmp_path / "control", None)
    control = _run_candidate_tests(control_dir)
    assert control["passed"], control["output_tail"]

    mutant_results = []
    killed_count = 0
    for spec in MUTANTS:
        mutated_source = spec["apply"](source)
        assert mutated_source != source, f"{spec['id']} 未改动源码"
        mutant_dir = _build_overlay(tmp_path / spec["id"], mutated_source)
        run = _run_candidate_tests(mutant_dir)
        killed = not run["passed"]
        if killed:
            killed_count += 1
        mutant_results.append(
            {
                "id": spec["id"],
                "operator": spec["operator"],
                "operator_cn": spec["operator_cn"],
                "description": spec["description"],
                "killed": killed,
                "exit_code": run["exit_code"],
                "output_tail": run["output_tail"],
            }
        )

    total = len(mutant_results)
    survived = total - killed_count
    kill_rate = round(killed_count / total, 4)
    passed = kill_rate >= MIN_KILL_RATE
    report = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_file": "reference_solution/src/ledger_service.py",
        "source_sha256": source_sha,
        "total": total,
        "killed": killed_count,
        "survived": survived,
        "kill_rate": kill_rate,
        "threshold": MIN_KILL_RATE,
        "passed": passed,
        "control": {
            "exit_code": control["exit_code"],
            "passed": control["passed"],
        },
        "mutants": mutant_results,
    }

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "mutation_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# 变异测试报告（订单 16926）",
        "",
        f"- 生成时间：`{report['generated_at']}`",
        f"- 变异目标：`{report['source_file']}` (sha256 `{source_sha[:16]}…`)",
        f"- 变异体总数：**{total}**；杀死：**{killed_count}**；存活：**{survived}**",
        f"- 杀死率：**{kill_rate * 100:.2f}%**（阈值 >= {MIN_KILL_RATE * 100:.0f}%）",
        f"- 结论：**{'PASS' if passed else 'FAIL'}**",
        "",
        "| 变异体 | 算子 | 说明 | 结果 | pytest exit_code |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in mutant_results:
        lines.append(
            f"| {item['id']} | {item['operator_cn']} ({item['operator']}) | "
            f"{item['description']} | {'KILLED' if item['killed'] else 'SURVIVED'} | "
            f"{item['exit_code']} |"
        )
    lines.append("")
    (REPORTS_DIR / "mutation_report.md").write_text("\n".join(lines), encoding="utf-8")

    assert total == 6
    assert passed, report
    assert kill_rate >= 0.8


def test_committed_mutation_report_file_matches_threshold():
    report_path = REPORTS_DIR / "mutation_report.json"
    markdown_path = REPORTS_DIR / "mutation_report.md"
    assert report_path.is_file()
    assert markdown_path.is_file()
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["total"] == 6
    assert report["killed"] + report["survived"] == report["total"]
    assert report["kill_rate"] == round(report["killed"] / report["total"], 4)
    assert report["kill_rate"] >= 0.8
    assert report["passed"] is True
    assert len(report["mutants"]) == 6
    operators = {item["operator"] for item in report["mutants"]}
    assert operators == {"delete-line", "boolean", "arithmetic", "index"}
    markdown = markdown_path.read_text(encoding="utf-8")
    assert "PASS" in markdown
    assert str(report["total"]) in markdown
    assert str(report["killed"]) in markdown
