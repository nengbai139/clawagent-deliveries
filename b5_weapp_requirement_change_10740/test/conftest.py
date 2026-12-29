import os
import sys
from pathlib import Path

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
TEST_DIR = Path(__file__).resolve().parent
for _path in (str(PACKAGE_ROOT), str(TEST_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from verifier import checks  # noqa: E402
from verifier.config import load_config  # noqa: E402


@pytest.fixture(scope="session")
def package_root():
    return PACKAGE_ROOT


@pytest.fixture(scope="session")
def submission_name():
    return os.environ.get("B5_SUBMISSION", "reference_solution")


@pytest.fixture(scope="session")
def submission_workspace(submission_name):
    with checks.prepared_submission(submission_name) as workdir:
        yield workdir


@pytest.fixture(scope="session")
def verifier_config():
    return load_config()
