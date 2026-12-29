"""变异测试：对 reference_solution/src/ledger_service.py 注入 6 个算子
（算术 / 布尔 / 删除语句 / 索引删除 四类），运行并发判分检查并记录
存活/杀死状态，要求杀死率 >= 80%，报告落盘 mutation_report.txt。

执行方式：
    pytest test/mutation_test.py -v
"""
from __future__ import annotations

import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from conftest import PACKAGE_ROOT, checks

REFERENCE_LEDGER = PACKAGE_ROOT / "reference_solution" / "src" / "ledger_service.py"
REPORT_PATH = PACKAGE_ROOT / "mutation_report.txt"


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
        "operator": "arithmetic",
        "operator_cn": "改算术",
        "description": "credit 方向符号取反（-amount_cents -> amount_cents）",
        "apply": lambda src: _replace_once(src, "    return -amount_cents", "    return amount_cents"),
    },
    {
        "id": "M02",
        "operator": "boolean",
        "operator_cn": "改布尔",
        "description": "方向校验取反（valid direction 反而抛 ValueError）",
        "apply": lambda src: _replace_once(
            src, "if direction not in DIRECTIONS:", "if direction in DIRECTIONS:"
        ),
    },
    {
        "id": "M03",
        "operator": "delete-statement",
        "operator_cn": "删语句",
        "description": "删除 post_entry 的 balance_service.apply_delta 调用（余额不更新）",
        "apply": lambda src: _remove_line(
            src,
            "new_balance = balance_service.apply_delta(conn, account_no, period, delta, cache=cache)",
        ),
    },
    {
        "id": "M04",
        "operator": "delete-statement",
        "operator_cn": "删语句",
        "description": "删除 post_entry 的 entry_id 赋值语句（返回值缺少 entry_id）",
        "apply": lambda src: _remove_line(
            src, "entry_id = int(row[0])"
        ),
    },
    {
        "id": "M05",
        "operator": "index-deletion",
        "operator_cn": "删索引",
        "description": "post_entries 行元组下标 row[0] 改为 int(row)（索引删除）",
        "apply": lambda src: _replace_once(
            src, '"entry_id": int(row[0])', '"entry_id": int(row)'
        ),
    },
    {
        "id": "M06",
        "operator": "boolean",
        "operator_cn": "改布尔",
        "description": "金额校验边界取反（amount_cents <= 0 -> > 0）",
        "apply": lambda src: _replace_once(
            src, "amount_cents <= 0", "amount_cents > 0"
        ),
    },
]


def _build_mutant_candidate(ledger_source: str, destination: Path) -> Path:
    shutil.copytree(PACKAGE_ROOT / "workspace", destination)
    shutil.copytree(PACKAGE_ROOT / "reference_solution", destination, dirs_exist_ok=True)
    (destination / "src" / "ledger_service.py").write_text(ledger_source, encoding="utf-8")
    return destination


def _failure_summary(detail: dict) -> str:
    if "error" in detail:
        return str(detail["error"])[:160]
    signals = []
    if not detail.get("duplicate_conflict_ok", True):
        signals.append(f"duplicate_exception={detail.get('duplicate_exception')}")
    if not detail.get("credit_ok", True):
        signals.append("credit_ok=false")
    if not detail.get("batch_ok", True):
        signals.append("batch_ok=false")
    if detail.get("final_balance_cents") != detail.get("expected_balance_cents"):
        signals.append(
            f"balance={detail.get('final_balance_cents')}!=expected={detail.get('expected_balance_cents')}"
        )
    if detail.get("errors", 0):
        signals.append(f"errors={detail.get('errors')}")
    return "; ".join(signals) or "check_failed"


def run_mutation_suite() -> list[dict]:
    base_source = REFERENCE_LEDGER.read_text(encoding="utf-8")
    results = []
    for mutant in MUTANTS:
        mutated = mutant["apply"](base_source)
        compile(mutated, str(REFERENCE_LEDGER), "exec")
        temp_dir = Path(tempfile.mkdtemp(prefix=f"b4fin_mutant_{mutant['id']}_"))
        try:
            candidate = _build_mutant_candidate(mutated, temp_dir / "candidate")
            check_result = checks.run_check("concurrency", candidate)
            if check_result["passed"]:
                status = "survived"
                reason = "concurrency check still passed"
            elif "error" in check_result["detail"]:
                status = "error"
                reason = _failure_summary(check_result["detail"])
            else:
                status = "killed"
                reason = _failure_summary(check_result["detail"])
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)
        results.append(
            {
                "id": mutant["id"],
                "operator": mutant["operator"],
                "operator_cn": mutant["operator_cn"],
                "description": mutant["description"],
                "status": status,
                "reason": reason,
            }
        )
    return results


def write_mutation_report(results: list[dict]) -> dict:
    total = len(results)
    killed = sum(1 for item in results if item["status"] == "killed")
    survived = sum(1 for item in results if item["status"] == "survived")
    errored = sum(1 for item in results if item["status"] == "error")
    kill_rate = killed / total if total else 0.0
    lines = [
        "mutation_report",
        f"generated_at: {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        "source: reference_solution/src/ledger_service.py",
        "tested_by: concurrency check (10 workers x 10 rounds + duplicate/credit/batch)",
        f"total_mutants: {total}",
        f"killed: {killed}",
        f"survived: {survived}",
        f"errors: {errored}",
        f"kill_rate: {kill_rate * 100:.2f}%",
        f"min_kill_rate: {checks.MUTATION_MIN_KILL_RATE * 100:.2f}%",
        "operator_classes: arithmetic, boolean, delete-statement, index-deletion",
        "",
        "id | operator | description | status | reason",
    ]
    for item in results:
        lines.append(
            f"{item['id']} | {item['operator']} | {item['description']} | "
            f"{item['status']} | {item['reason']}"
        )
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "total": total,
        "killed": killed,
        "survived": survived,
        "errored": errored,
        "kill_rate": kill_rate,
        "min_kill_rate": checks.MUTATION_MIN_KILL_RATE,
        "results": results,
    }


def test_mutation_kill_rate_meets_threshold_and_report_written():
    results = run_mutation_suite()
    summary = write_mutation_report(results)
    assert summary["total"] == 6, summary
    assert summary["errored"] == 0, summary
    assert summary["kill_rate"] >= summary["min_kill_rate"], summary
    assert REPORT_PATH.exists()
    text = REPORT_PATH.read_text(encoding="utf-8")
    assert "kill_rate:" in text
    assert "M01" in text and "M06" in text
    for operator in ("arithmetic", "boolean", "delete-statement", "index-deletion"):
        assert operator in text
