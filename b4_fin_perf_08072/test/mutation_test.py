"""变异测试：向参考解的 ledger_service.py / 索引迁移注入 6 个变异算子并运行全量判分测试。

覆盖四类算子：
  - arithmetic（2 个）
  - boolean（2 个）
  - statement_deletion（1 个）
  - index_deletion（1 个）

结果写入仓库根 `mutation_report.txt`；杀死率 < 80% 或任一变异体无法执行即判失败。
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
TEST_FILES = [
    "test/migration_test.py",
    "test/cache_test.py",
    "test/concurrency_test.py",
    "test/perf_test.py",
]

MUTANTS = [
    {
        "id": "M01",
        "category": "arithmetic",
        "file": "src/ledger_service.py",
        "operator": "return amount_cents - fee_cents -> return amount_cents + fee_cents",
        "old": "return amount_cents - fee_cents",
        "new": "return amount_cents + fee_cents",
    },
    {
        "id": "M02",
        "category": "arithmetic",
        "file": "src/ledger_service.py",
        "operator": "ELSE -(amount_cents - fee_cents) -> ELSE (amount_cents - fee_cents)",
        "old": "ELSE -(amount_cents - fee_cents)",
        "new": "ELSE (amount_cents - fee_cents)",
    },
    {
        "id": "M03",
        "category": "boolean",
        "file": "src/ledger_service.py",
        "operator": "fee_cents > amount_cents -> fee_cents >= amount_cents",
        "old": "if fee_cents > amount_cents:",
        "new": "if fee_cents >= amount_cents:",
    },
    {
        "id": "M04",
        "category": "boolean",
        "file": "src/ledger_service.py",
        "operator": "direction not in ALLOWED_DIRECTIONS -> direction in ALLOWED_DIRECTIONS",
        "old": "if direction not in ALLOWED_DIRECTIONS:",
        "new": "if direction in ALLOWED_DIRECTIONS:",
    },
    {
        "id": "M05",
        "category": "statement_deletion",
        "file": "src/ledger_service.py",
        "operator": "delete success-path conn.commit() statement",
        "old": "    conn.commit()\n    return LedgerEntry(",
        "new": "    return LedgerEntry(",
    },
    {
        "id": "M06",
        "category": "index_deletion",
        "file": "migrations/V2__add_balance_index.sql",
        "operator": "delete CREATE INDEX idx_ledger_entries_account_posted statement",
        "old": "CREATE INDEX idx_ledger_entries_account_posted ON ledger_entries (account_id, posted_at DESC) INCLUDE (direction, amount_cents, fee_cents) WHERE status = 'posted';",
        "new": "-- mutation M06: index creation deleted",
    },
]


def _build_reference(tree: Path) -> None:
    shutil.copytree(ROOT / "workspace", tree, dirs_exist_ok=True)
    shutil.copytree(ROOT / "reference_solution", tree, dirs_exist_ok=True)


def _run_suite(solution_dir: Path, junit_path: Path, timeout: int = 600):
    env = os.environ.copy()
    env["FIN_SOLUTION_ROOT"] = str(solution_dir)
    # 变异测试固定数据量以缩短总时长；全部 4 个判分测试文件仍完整执行。
    env.setdefault("FIN_SEED_ROWS", "250000")
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "--tb=no",
        "-p",
        "no:cacheprovider",
        "--junitxml",
        str(junit_path),
        *TEST_FILES,
    ]
    began = time.perf_counter()
    proc = subprocess.run(
        cmd,
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    elapsed = time.perf_counter() - began
    failed_tests: list[str] = []
    if junit_path.exists():
        tree = ET.parse(junit_path)
        for testcase in tree.getroot().iter("testcase"):
            if testcase.find("failure") is not None or testcase.find("error") is not None:
                failed_tests.append(testcase.get("name", "?"))
    return proc.returncode, elapsed, failed_tests


def test_mutation_six_operators_kill_rate_at_least_80_percent():
    baseline_root = Path(tempfile.mkdtemp(prefix="fin_mutation_base_"))
    report_path = ROOT / "mutation_report.txt"
    report_lines: list[str] = []
    try:
        _build_reference(baseline_root)
        baseline_junit = baseline_root / "baseline_junit.xml"
        baseline_rc, baseline_elapsed, baseline_failed = _run_suite(
            baseline_root, baseline_junit
        )
        started_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        report_lines.append("mutation_report.txt")
        report_lines.append(f"generated_at_utc={started_utc}")
        report_lines.append(
            f"baseline: returncode={baseline_rc} elapsed={baseline_elapsed:.2f}s "
            f"failed={len(baseline_failed)}"
        )
        assert baseline_rc == 0, (
            "reference solution baseline must pass before mutation testing; "
            f"failed={baseline_failed}"
        )

        records = []
        for mutant in MUTANTS:
            mutant_root = Path(tempfile.mkdtemp(prefix=f"fin_mutant_{mutant['id']}_"))
            try:
                _build_reference(mutant_root)
                target_file = mutant_root / mutant["file"]
                original = target_file.read_text(encoding="utf-8")
                occurrences = original.count(mutant["old"])
                if occurrences != 1:
                    raise AssertionError(
                        f"{mutant['id']} anchor matched {occurrences} times in {mutant['file']}"
                    )
                mutated = original.replace(mutant["old"], mutant["new"], 1)
                target_file.write_text(mutated, encoding="utf-8")
                if target_file.suffix == ".py":
                    py_compile.compile(str(target_file), doraise=True)
                junit_path = mutant_root / "junit.xml"
                rc, elapsed, failed = _run_suite(mutant_root, junit_path)
                status = "KILLED" if rc != 0 else "SURVIVED"
                records.append(
                    {
                        "mutant": mutant,
                        "status": status,
                        "elapsed": elapsed,
                        "failed_tests": failed,
                    }
                )
                report_lines.append(
                    f"{mutant['id']} | category={mutant['category']} | "
                    f"file={mutant['file']} | operator={mutant['operator']} | "
                    f"status={status} | elapsed={elapsed:.2f}s | "
                    f"killed_by={','.join(failed[:5]) if failed else '-'}"
                )
            finally:
                shutil.rmtree(mutant_root, ignore_errors=True)

        total = len(records)
        killed = sum(1 for rec in records if rec["status"] == "KILLED")
        kill_rate = killed / total if total else 0.0
        categories = {rec["mutant"]["category"] for rec in records}
        report_lines.append(
            f"summary: total={total} killed={killed} survived={total - killed} "
            f"kill_rate={kill_rate:.4f}"
        )
        report_lines.append(
            "categories: " + ",".join(sorted(categories))
        )
        report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

        assert total == 6
        assert categories == {
            "arithmetic",
            "boolean",
            "statement_deletion",
            "index_deletion",
        }
        assert kill_rate >= 0.8, (
            f"mutation kill rate {kill_rate:.2%} below required 80%: "
            f"{[r['mutant']['id'] + ':' + r['status'] for r in records]}"
        )
    finally:
        shutil.rmtree(baseline_root, ignore_errors=True)