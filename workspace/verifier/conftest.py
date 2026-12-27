import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness import Workbench, WorkspaceConfig


@pytest.fixture(scope="session")
def config():
    return WorkspaceConfig.from_env()


@pytest.fixture(scope="session")
def workbench(config):
    bench = Workbench(config)
    bench.start()
    yield bench
    bench.stop()
