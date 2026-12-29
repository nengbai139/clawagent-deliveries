from __future__ import annotations

import sys
from pathlib import Path

import pytest

B4_ROOT = Path(__file__).resolve().parent.parent
if str(B4_ROOT) not in sys.path:
    sys.path.insert(0, str(B4_ROOT))
if str(B4_ROOT / "workspace") not in sys.path:
    sys.path.insert(0, str(B4_ROOT / "workspace"))


@pytest.fixture(scope="session", autouse=True)
def pg_cluster():
    from scripts.pg_local import ensure_cluster

    ensure_cluster()
    yield
