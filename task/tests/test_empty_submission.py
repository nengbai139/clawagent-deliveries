"""验收标准 2：空提交必须至少有一条判分测试失败（非零退出码）。"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from task.tests.conftest import (
    DEFAULT_SOLUTION_MODULE,
    current_solution_module_name,
)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_empty_submission_fails_grading():
    if current_solution_module_name() != DEFAULT_SOLUTION_MODULE:
        pytest.skip("在空提交/基线试做判分进程内不重复嵌套检查")
    env = os.environ.copy()
    env["EMR_SOLUTION_MODULE"] = "task.empty_submission"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "task/tests/test_api.py",
            "task/tests/test_cache_layer.py",
            "task/tests/test_query_path.py",
            "-q",
            "-x",
            "--no-header",
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    combined = proc.stdout + proc.stderr
    assert proc.returncode != 0, combined
    assert "failed" in combined.lower(), combined
