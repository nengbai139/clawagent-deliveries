#!/usr/bin/env python3
"""空提交反例校验：仅保留签名不实现核心逻辑的提交必须判分失败（非 0 退出码）。"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ENV_DIR, REFERENCE, ROOT, VERIFIER_DIR, ensure_database, fail, pass_  # noqa: E402
from _common import run_pytest  # noqa: E402

EMPTY_FIXTURE = VERIFIER_DIR / "fixtures" / "empty_submission" / "app"


def main() -> int:
    try:
        ensure_database()
    except Exception as exc:
        return fail(f"negative_check: database not reachable: {exc}")

    with tempfile.TemporaryDirectory(prefix="finobs_negative_") as tmp_dir:
        tmp = Path(tmp_dir)
        (tmp / "env").mkdir(parents=True)
        shutil.copy2(ENV_DIR / "init.sql", tmp / "env" / "init.sql")
        shutil.copy2(ENV_DIR / "seed.py", tmp / "env" / "seed.py")
        ref = tmp / "reference"
        ref.mkdir()
        shutil.copytree(REFERENCE / "tests", ref / "tests", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(
            REFERENCE / "migrations", ref / "migrations", ignore=shutil.ignore_patterns("__pycache__")
        )
        (ref / "app").mkdir()
        for name in ("__init__.py", "config.py"):
            shutil.copy2(REFERENCE / "app" / name, ref / "app" / name)
        for name in ("ledger_svc.py", "observe.py"):
            shutil.copy2(EMPTY_FIXTURE / name, ref / "app" / name)

        result = run_pytest(
            ["tests"],
            cwd=ref,
            extra_env={
                "FINOBS_HARBOR_ROOT": str(tmp),
                "PYTHONPATH": str(ref),
            },
            capture=True,
        )
        output = (result.stdout or "") + (result.stderr or "")
        failed_lines = [line for line in output.splitlines() if line.startswith("FAILED ")]
        summary = [line for line in output.splitlines() if " failed" in line or " error" in line]
        if result.returncode == 0:
            return fail("negative_check: empty submission unexpectedly PASSED pytest")
        print(
            f"  empty submission pytest exit_code={result.returncode}, "
            f"failed_tests={len(failed_lines)}",
            flush=True,
        )
        if summary:
            print(f"  summary: {summary[-1].strip()}", flush=True)
        for line in failed_lines[:5]:
            print(f"  {line.strip()}", flush=True)
        print(
            f"FAIL (expected): negative_check: empty submission rejected (exit_code={result.returncode})",
            flush=True,
        )
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
