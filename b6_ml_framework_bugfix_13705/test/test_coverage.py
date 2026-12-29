"""覆盖率闸门测试：要求待测 TensorGraph 源码行覆盖率 >= 85%。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEST_DIR = Path(__file__).resolve().parent


def test_line_coverage_of_src_at_least_85(tmp_path):
    """在子进程中跑功能测试并统计 TENSORGRAPH_SRC_DIR 的行覆盖率，断言 >= 85%。"""
    src_dir = Path(os.environ["TENSORGRAPH_SRC_DIR"])
    cov_json = tmp_path / "coverage.json"
    env = os.environ.copy()
    env["COVERAGE_FILE"] = str(tmp_path / ".coverage")
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        str(TEST_DIR / "test_autograd.py"),
        str(TEST_DIR / "test_optimizer.py"),
        "-q",
        "--no-header",
        "-p",
        "no:cacheprovider",
        f"--cov={src_dir}",
        f"--cov-report=json:{cov_json}",
    ]
    result = subprocess.run(
        cmd, cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=180
    )
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads(cov_json.read_text(encoding="utf-8"))
    percent = report["totals"]["percent_covered"]
    assert percent >= 85.0, f"line coverage {percent:.2f}% < 85%"
