"""判分入口：跑 grading_tests.py，打印得分与 PASS/FAIL，返回退出码。"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOTAL_TESTS = 7


def main() -> int:
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "grading/grading_tests.py",
        "-q",
        "--tb=short",
        *sys.argv[1:],
    ]
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    sys.stdout.write(proc.stdout)
    sys.stderr.write(proc.stderr)
    match = re.search(r"(\d+) passed", proc.stdout)
    passed = int(match.group(1)) if match else 0
    print(f"SCORE: {passed}/{TOTAL_TESTS}")
    if proc.returncode == 0 and passed == TOTAL_TESTS:
        print("PASS")
        return 0
    print("FAIL")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
