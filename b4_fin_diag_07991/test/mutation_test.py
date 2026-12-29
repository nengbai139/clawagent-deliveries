"""变异测试运行器（订单 17004 · 财务中台故障诊断）。

对 reference_solution/ledger_service.py 注入四类共 8 个变异体：
arithmetic_reversal（2）、delete_statement（2）、return_replacement（2）、
condition_negation（2）。每个变异体在隔离的临时 workspace 副本上运行
tests/test_service_units.py；任一用例失败即视为该变异体被杀死。
结果写入 b4_fin_diag_07991/mutation_report.txt。

CLI:
    python test/mutation_test.py
Pytest:
    pytest test/mutation_test.py -q   # 采集 test_mutation_score
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import psycopg2

B4_ROOT = Path(__file__).resolve().parent.parent
if str(B4_ROOT) not in sys.path:
    sys.path.insert(0, str(B4_ROOT))
if str(B4_ROOT / "workspace") not in sys.path:
    sys.path.insert(0, str(B4_ROOT / "workspace"))

import config  # noqa: E402
from scripts.pg_local import ensure_cluster  # noqa: E402
from verifier.run import prepare_workspace  # noqa: E402

MUTANTS = [
    {
        "id": "M01",
        "operator": "arithmetic_reversal",
        "description": "转账转出余额 SQL：balance_cents - amount 改为 + amount",
        "old": "                SET balance_cents = balance_cents - %s,",
        "new": "                SET balance_cents = balance_cents + %s,",
    },
    {
        "id": "M02",
        "operator": "arithmetic_reversal",
        "description": "对账重算余额：debit 符号由 -amount 改为 +amount",
        "old": "                        SELECT SUM(CASE WHEN le.entry_type = 'credit' THEN le.amount_cents ELSE -le.amount_cents END)",
        "new": "                        SELECT SUM(CASE WHEN le.entry_type = 'credit' THEN le.amount_cents ELSE le.amount_cents END)",
    },
    {
        "id": "M03",
        "operator": "delete_statement",
        "description": "删除 transfer 中的 credit 总账分录 INSERT",
        "old": '''            cur.execute(
                """
                INSERT INTO ledger_entry (batch_id, account_id, entry_type, amount_cents, posted_at, memo)
                VALUES (NULL, %s, 'credit', %s, now(), %s)
                """,
                (to_id, amount_cents, memo),
            )''',
        "new": "            pass  # mutant: deleted credit ledger insert",
    },
    {
        "id": "M04",
        "operator": "delete_statement",
        "description": "删除 reconcile_batches 中清理半提交分录的 DELETE",
        "old": '''                cur.execute(
                    """
                    DELETE FROM ledger_entry
                    WHERE batch_id IN (SELECT batch_id FROM b4_broken_batches)
                    """
                )''',
        "new": "                pass  # mutant: deleted ledger cleanup",
    },
    {
        "id": "M05",
        "operator": "return_replacement",
        "description": "reconcile_batches 返回值 repaired 替换为 0",
        "old": "        return repaired\n",
        "new": "        return 0\n",
    },
    {
        "id": "M06",
        "operator": "return_replacement",
        "description": "list_statement 返回值 result 替换为空列表",
        "old": "    return result\n",
        "new": "    return []\n",
    },
    {
        "id": "M07",
        "operator": "condition_negation",
        "description": "transfer 同账户校验 from_id == to_id 取反为 !=",
        "old": "    if from_id == to_id:\n",
        "new": "    if from_id != to_id:\n",
    },
    {
        "id": "M08",
        "operator": "condition_negation",
        "description": "对账半提交判定 HAVING 中 <> 取反为 =",
        "old": '''                HAVING COALESCE(SUM(CASE WHEN le.entry_type = 'debit' THEN le.amount_cents ELSE 0 END), 0) <> sb.total_cents
                    OR COALESCE(SUM(CASE WHEN le.entry_type = 'credit' THEN le.amount_cents ELSE 0 END), 0) <> sb.total_cents''',
        "new": '''                HAVING COALESCE(SUM(CASE WHEN le.entry_type = 'debit' THEN le.amount_cents ELSE 0 END), 0) = sb.total_cents
                    OR COALESCE(SUM(CASE WHEN le.entry_type = 'credit' THEN le.amount_cents ELSE 0 END), 0) = sb.total_cents''',
    },
]


def _run_unit_tests(workspace_dir: Path | None) -> tuple[int, str]:
    env = os.environ.copy()
    if workspace_dir is not None:
        env["B4_TEST_WORKSPACE_DIR"] = str(workspace_dir)
    else:
        env.pop("B4_TEST_WORKSPACE_DIR", None)
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/test_service_units.py",
            "-q",
            "-x",
            "-p",
            "no:cacheprovider",
            "--timeout=120",
        ],
        cwd=str(B4_ROOT),
        env=env,
        text=True,
        capture_output=True,
        timeout=180,
    )
    return proc.returncode, proc.stdout + proc.stderr


def _apply_mutation(workspace_dir: Path, mutant: dict) -> None:
    target = workspace_dir / "ledger_service.py"
    original = target.read_text(encoding="utf-8")
    count = original.count(mutant["old"])
    if count != 1:
        raise RuntimeError(f"{mutant['id']} pattern matched {count} times (expected 1)")
    mutated = original.replace(mutant["old"], mutant["new"])
    target.write_text(mutated, encoding="utf-8")


def _environment_summary() -> dict:
    settings = config.load_settings()
    pg_version = ""
    try:
        conn = psycopg2.connect(settings.maintenance_url())
        with conn.cursor() as cur:
            cur.execute("SHOW server_version")
            pg_version = cur.fetchone()[0]
        conn.close()
    except Exception:  # noqa: BLE001
        pg_version = "unknown"
    import pytest as pytest_module

    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "pytest": pytest_module.__version__,
        "psycopg2": psycopg2.__version__,
        "postgres": pg_version,
    }


def run_mutation_suite(write_report: bool = True) -> dict:
    ensure_cluster()
    settings = config.load_settings()
    started = time.time()
    baseline_rc, baseline_output = _run_unit_tests(None)
    if baseline_rc != 0:
        raise RuntimeError(f"baseline unit tests failed (rc={baseline_rc}):\n{baseline_output}")
    results = []
    for mutant in MUTANTS:
        workspace_dir = prepare_workspace("reference")
        try:
            _apply_mutation(workspace_dir, mutant)
            began = time.perf_counter()
            rc, output = _run_unit_tests(workspace_dir)
            elapsed_ms = round((time.perf_counter() - began) * 1000.0, 1)
        finally:
            shutil.rmtree(workspace_dir.parent, ignore_errors=True)
        if rc != 0:
            match = re.search(r"FAILED\s+(\S+::\S+)", output)
            killed_by = match.group(1) if match else f"pytest_exit_{rc}"
            status = "killed"
        else:
            killed_by = ""
            status = "survived"
        results.append(
            {
                "id": mutant["id"],
                "operator": mutant["operator"],
                "description": mutant["description"],
                "status": status,
                "killed_by": killed_by,
                "elapsed_ms": elapsed_ms,
            }
        )
    total = len(results)
    killed = sum(1 for item in results if item["status"] == "killed")
    survived = total - killed
    kill_rate = round(killed / total * 100.0, 2) if total else 0.0
    summary = {
        "total": total,
        "killed": killed,
        "survived": survived,
        "kill_rate_percent": kill_rate,
        "threshold_percent": settings.mutation_min_kill,
        "passed": kill_rate >= settings.mutation_min_kill,
        "baseline_tests_passed": baseline_rc == 0,
        "elapsed_ms": round((time.time() - started) * 1000.0, 1),
        "environment": _environment_summary(),
        "mutants": results,
    }
    if write_report:
        write_mutation_report(summary)
    return summary


def write_mutation_report(summary: dict) -> Path:
    env = summary["environment"]
    lines = [
        "====================================================================",
        "变异测试报告 · 订单 17004 财务中台故障诊断与恢复",
        "====================================================================",
        f"目标文件: reference_solution/ledger_service.py",
        f"测试套件: tests/test_service_units.py",
        f"运行环境: Python {env['python']} | pytest {env['pytest']} | "
        f"psycopg2 {env['psycopg2']} | PostgreSQL {env['postgres']} | {env['platform']}",
        "变异算子类别: arithmetic_reversal, delete_statement, return_replacement, condition_negation",
        "说明: 使用自研确定性变异运行器（与 mutmut 同类的四类算子）；每个变异体在隔离 workspace 副本上运行集成测试。",
        "",
        f"summary: total={summary['total']} killed={summary['killed']} "
        f"survived={summary['survived']} kill_rate={summary['kill_rate_percent']:.2f}% "
        f"threshold={summary['threshold_percent']:.0f}% passed={summary['passed']}",
        f"baseline_tests_passed={summary['baseline_tests_passed']} "
        f"elapsed_ms={summary['elapsed_ms']}",
        "",
        "--------------------------------------------------------------------",
        "id  | operator            | status   | killed_by                                      | description",
        "--------------------------------------------------------------------",
    ]
    for item in summary["mutants"]:
        killed_by = item["killed_by"] or "-"
        lines.append(
            f"{item['id']:3s} | {item['operator']:19s} | {item['status']:8s} | "
            f"{killed_by:46s} | {item['description']}"
        )
    lines.append("--------------------------------------------------------------------")
    lines.append(json.dumps(summary, ensure_ascii=False, indent=2))
    report_path = B4_ROOT / "mutation_report.txt"
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report_path


def test_mutation_score():
    summary = run_mutation_suite(write_report=True)
    assert summary["total"] >= 6
    assert summary["kill_rate_percent"] >= summary["threshold_percent"], summary
    assert (B4_ROOT / "mutation_report.txt").exists()


if __name__ == "__main__":
    result = run_mutation_suite(write_report=True)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
