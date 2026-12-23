#!/usr/bin/env python3
"""Negative + alternative-implementation checks for the verifier itself.

Case A (incomplete implementation): run the verifier with the unoptimised
  workspace standing in as the candidate -> must FAIL perf and trap checks.
Case B (evasion: optimised SQL + cache, but no indexes): must FAIL trap checks
  while functional/regression still pass, proving the trap catches "cache only".
Case C (a different correct implementation): alternative index names/columns and
  CACHE_TTL_MS=0 (cache disabled) -> must PASS everything.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

CASE_B_INDEX_SQL = """
-- Evasion variant: keeps a single order_items index but no index on orders.
CREATE INDEX IF NOT EXISTS idx_order_items_order_id
  ON order_items(order_id);
"""

CASE_B_DOWN_SQL = """
DROP INDEX IF EXISTS idx_order_items_order_id;
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS products;
"""

ALT_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_alt_orders_order
  ON orders(created_at, id);

CREATE INDEX IF NOT EXISTS idx_alt_orders_status
  ON orders(status, created_at, id);

CREATE INDEX IF NOT EXISTS idx_alt_orders_user
  ON orders(user_id, created_at, id);

CREATE INDEX IF NOT EXISTS idx_alt_items_order
  ON order_items(order_id);
"""

ALT_DOWN_SQL = """
DROP INDEX IF EXISTS idx_alt_items_order;
DROP INDEX IF EXISTS idx_alt_orders_user;
DROP INDEX IF EXISTS idx_alt_orders_status;
DROP INDEX IF EXISTS idx_alt_orders_order;
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS products;
"""


def ensure_dist(project: Path) -> None:
    if not (project / "dist" / "index.html").exists():
        subprocess.run(["npm", "run", "build"], cwd=str(project), check=True, capture_output=True, text=True)


def make_variant(tmpdir: Path, name: str) -> Path:
    dst = tmpdir / name
    dst.mkdir(parents=True)
    ref = ROOT / "reference"
    shutil.copy2(ref / "package.json", dst / "package.json")
    for sub in ("server", "db", "src", "dist"):
        shutil.copytree(ref / sub, dst / sub)
    (dst / "node_modules").symlink_to(ref / "node_modules", target_is_directory=True)
    return dst


def run_verify(reference_arg: str, extra_args: list[str], env: dict | None = None) -> tuple[int, str]:
    cmd = [
        sys.executable,
        "scripts/verify.py",
        "--workspace",
        "./workspace",
        "--reference",
        reference_arg,
        "--no-build",
        *extra_args,
    ]
    proc = subprocess.run(
        cmd,
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=240,
    )
    return proc.returncode, proc.stdout + proc.stderr


def tail_lines(text: str, predicate, limit: int = 12) -> str:
    hits = [ln for ln in text.splitlines() if predicate(ln)]
    return "\n".join(hits[-limit:])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep-artifacts", action="store_true")
    args = parser.parse_args()

    ensure_dist(ROOT / "workspace")
    ensure_dist(ROOT / "reference")
    tmpdir = Path(tempfile.mkdtemp(prefix="verify-18947-neg-"))
    results: list[tuple[str, bool, str]] = []

    try:
        # Case A: unoptimised workspace as candidate.
        print("== Case A: incomplete implementation (workspace as reference candidate) ==")
        rc_a, out_a = run_verify("./workspace", ["--rounds", "1", "--iterations", "5"])
        perf_failed_line = any(
            "perf P95 <=" in ln and "FAILED" in ln for ln in out_a.splitlines()
        )
        checks_a = {
            "nonzero exit": rc_a != 0,
            "perf failed": perf_failed_line,
            "trap failed": "trap 0/4 FAILED" in out_a or "FAILED" in tail_lines(out_a, lambda l: l.startswith("trap ")),
            "functional passed (baseline still meets API contract)": "functional: 12/12 passed" in out_a,
        }
        for label, ok in checks_a.items():
            print(f"  [{'PASS' if ok else 'FAIL'}] {label}")
        print(tail_lines(out_a, lambda l: l.startswith("[FAIL]") or l.startswith("perf P95") or l.startswith("trap "), 10))
        results.append(("Case A incomplete implementation rejected", all(checks_a.values()), "\n".join(f"{k}={v}" for k, v in checks_a.items())))

        # Case B: optimised SQL + cache but no indexes (evasion).
        print("\n== Case B: evasion (cache + optimised SQL, indexes removed) ==")
        no_index = make_variant(tmpdir, "variant-no-index")
        ws_migrate_for_b = (ROOT / "workspace" / "db" / "migrate.sql").read_text(encoding="utf-8")
        (no_index / "db" / "migrate.sql").write_text(ws_migrate_for_b + "\n" + CASE_B_INDEX_SQL, encoding="utf-8")
        (no_index / "db" / "down.sql").write_text(CASE_B_DOWN_SQL, encoding="utf-8")
        rc_b, out_b = run_verify(str(no_index), ["--rounds", "1", "--iterations", "5"])
        checks_b = {
            "nonzero exit": rc_b != 0,
            "functional still passes": "functional: 12/12 passed" in out_b,
            "regression still passes": "regression: 6/6 passed" in out_b,
            "required indexes trap fails": "[FAIL] verifier/trap.py::test_required_indexes" in out_b,
            "list trace trap fails": "[FAIL] verifier/trap.py::test_list_query_trace" in out_b,
        }
        for label, ok in checks_b.items():
            print(f"  [{'PASS' if ok else 'FAIL'}] {label}")
        print(tail_lines(out_b, lambda l: l.startswith("[FAIL]") or l.startswith("trap:") or l.startswith("trap "), 8))
        results.append(("Case B cache-only/no-index evasion rejected", all(checks_b.values()), "\n".join(f"{k}={v}" for k, v in checks_b.items())))

        # Case C: alternative correct implementation (different indexes, no cache).
        print("\n== Case C: different correct implementation (alt indexes + CACHE_TTL_MS=0) ==")
        alt = make_variant(tmpdir, "variant-alt")
        ws_migrate = (ROOT / "workspace" / "db" / "migrate.sql").read_text(encoding="utf-8")
        (alt / "db" / "migrate.sql").write_text(ws_migrate + "\n" + ALT_INDEX_SQL, encoding="utf-8")
        (alt / "db" / "down.sql").write_text(ALT_DOWN_SQL, encoding="utf-8")
        env_c = os.environ.copy()
        env_c["CACHE_TTL_MS"] = "0"
        rc_c, out_c = run_verify(str(alt), ["--rounds", "1", "--iterations", "50"], env=env_c)
        checks_c = {
            "zero exit": rc_c == 0,
            "functional 12/12": "functional: 12/12 passed" in out_c,
            "regression 6/6": "regression: 6/6 passed" in out_c,
            "trap 4/4": "trap: 4/4 passed" in out_c,
            "cache disabled (CACHE_TTL_MS=0)": "CACHE_TTL_MS=0" in out_c,
            "final summary passed": bool(
                re.search(
                    r"12 functional passed, 6 regression passed, perf P95 <= [0-9.]+ms passed, "
                    r"error_rate <= [0-9.]+% passed",
                    out_c,
                )
            ),
        }
        for label, ok in checks_c.items():
            print(f"  [{'PASS' if ok else 'FAIL'}] {label}")
        print(tail_lines(out_c, lambda l: l.startswith("config p95") or l.startswith("[perf] summary") or l.startswith("trap:") or l.startswith("12 functional"), 8))
        results.append(("Case C alternative correct implementation accepted", all(checks_c.values()), "\n".join(f"{k}={v}" for k, v in checks_c.items())))
    finally:
        if args.keep_artifacts:
            print(f"[artifacts] kept at {tmpdir}")
        else:
            shutil.rmtree(tmpdir, ignore_errors=True)

    print("\n== negative/alternative suite summary ==")
    all_ok = True
    for name, ok, detail in results:
        print(f"[{'PASS' if ok else 'FAIL'}] {name} — {'; '.join(detail.splitlines())}")
        all_ok = all_ok and ok
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
