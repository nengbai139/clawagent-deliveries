"""pytest 会话级就绪等待：只等待环境编排完成，不做任何判分断言。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest


def _harbor_root() -> Path:
    env = os.environ.get("EMR_HARBOR_ROOT")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[1]


ROOT = _harbor_root()
sys.path.insert(0, str(ROOT / "scripts"))

import config  # noqa: E402
import db  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _wait_for_environment() -> None:
    if os.environ.get("EMR_SKIP_READY_WAIT") == "1":
        return
    try:
        with db.connect(autocommit=True) as conn:
            fault = db.state_get(conn, "fault_injected")
    except Exception:
        return
    if fault != "true":
        return
    if os.environ.get("EMR_WAIT_READY", "1") != "1":
        return
    assert db.wait_for_state(
        "lock_holder_ready", "true", timeout=config.LOCK_WAIT_SECONDS
    ), "lock_holder_ready marker never appeared"
    if os.environ.get("EMR_SOLUTION") == "reference":
        assert db.wait_for_state(
            "reference_applied", "true", timeout=max(60.0, config.LOCK_WAIT_SECONDS)
        ), "reference_applied marker never appeared"
