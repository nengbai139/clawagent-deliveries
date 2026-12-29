"""Shared fixtures for order 22630 (cryptopatch benchmark task deliverables)."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
TASK_ROOT = REPO_ROOT / "cryptopatch_rsa_aes_13617"

sys.path.insert(0, str(TASK_ROOT / "verifier"))
import checks  # noqa: E402


@pytest.fixture(scope="session")
def task_root() -> Path:
    return TASK_ROOT


@pytest.fixture(scope="session")
def verifier() -> "checks":  # type: ignore[name-defined]
    return checks


@pytest.fixture(scope="session")
def rubric() -> dict:
    return checks.load_rubric()


@pytest.fixture(scope="session")
def empty_report() -> dict:
    return checks.evaluate(overlay={}, rounds=1, label="test-empty")


@pytest.fixture(scope="session")
def reference_report() -> dict:
    overlay = checks.overlay_from_dir(TASK_ROOT / "reference_solution")
    return checks.evaluate(overlay=overlay, rounds=1, label="test-reference")


@pytest.fixture(scope="session")
def trial_asset() -> dict:
    path = TASK_ROOT / "assets" / "model_trial_deepseek_flash.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def model_report(trial_asset: dict) -> dict:
    return checks.evaluate(
        overlay=trial_asset["submission_overlay"], rounds=1, label="test-model"
    )


@pytest.fixture(scope="session")
def vulnerable_workspace_results() -> dict:
    with tempfile.TemporaryDirectory(prefix="order22630_ws_") as tmp:
        tree = Path(tmp) / "workspace"
        checks.copy_tree(TASK_ROOT / "workspace", tree)
        target = Path(tmp) / "target"
        return {
            item: checks.run_cargo_test_bin(tree, target, bin_name)
            for item, (bin_name, _file) in checks.PUBLIC_TESTS.items()
        }
