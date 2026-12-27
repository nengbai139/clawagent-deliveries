"""标准 4 正向对照：独立编写的等价正确实现（不同写法）也必须全绿。"""
from __future__ import annotations

import shutil

from harness import REFERENCE_DIR, VERIFIER_DIR, copy_workspace, run_nested_pytest

SUITE = ["test_renewal_functional.py", "test_renewal_concurrency.py"]


def test_alternative_correct_implementation_passes_verifier(tmp_path):
    workspace = copy_workspace(REFERENCE_DIR, tmp_path / "alt_impl")
    shutil.copyfile(
        VERIFIER_DIR / "alt_impl" / "backend" / "RenewalService.java",
        workspace / "backend" / "src" / "main" / "java" / "com" / "b5" / "renewal" / "service" / "RenewalService.java",
    )
    shutil.copyfile(
        VERIFIER_DIR / "alt_impl" / "frontend" / "RenewalPage.vue",
        workspace / "frontend" / "src" / "views" / "RenewalPage.vue",
    )
    rc, output = run_nested_pytest(workspace, SUITE, tmp_path / "logs")
    assert rc == 0, f"alternative correct implementation failed:\n{output}"
    assert "failed" not in output.lower(), output
    assert "passed" in output, output
