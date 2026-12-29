from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from verifier import checks  # noqa: E402


@pytest.fixture(scope="session")
def package_root() -> Path:
    return PACKAGE_ROOT


@pytest.fixture(scope="session")
def workspace_root() -> Path:
    return PACKAGE_ROOT / "workspace"


@pytest.fixture(scope="session")
def reference_root() -> Path:
    return PACKAGE_ROOT / "reference_solution"


@pytest.fixture(scope="session")
def candidate_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """默认候选 = workspace + reference_solution 覆盖；B4FIN_CANDIDATE 可覆盖。"""
    env_candidate = os.environ.get("B4FIN_CANDIDATE")
    if env_candidate:
        return Path(env_candidate).resolve()
    target = tmp_path_factory.mktemp("b4fin_reference_overlay")
    shutil.copytree(PACKAGE_ROOT / "workspace", target, dirs_exist_ok=True)
    shutil.copytree(PACKAGE_ROOT / "reference_solution", target, dirs_exist_ok=True)
    return target


__all__ = ["checks", "PACKAGE_ROOT"]
