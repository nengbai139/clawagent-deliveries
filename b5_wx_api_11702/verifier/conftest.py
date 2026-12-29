"""pytest 共享夹具：按 B5_CANDIDATE_DIR（默认参考解）叠加并启动服务。"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from verifier import checks, mock_client


@pytest.fixture(scope="session")
def candidate_root() -> Path:
    raw = os.environ.get("B5_CANDIDATE_DIR")
    return Path(raw).resolve() if raw else mock_client.REFERENCE_DIR


@pytest.fixture(scope="session")
def ctx(candidate_root, tmp_path_factory):
    work = tmp_path_factory.mktemp("b5-verifier")
    root = mock_client.materialize_candidate(candidate_root, work / "solution")
    db_path = work / "members.db"
    with mock_client.ServerProcess(root, db_path) as server:
        yield checks.Context(
            candidate_root=candidate_root,
            root=root,
            db_path=db_path,
            client=mock_client.MockClient(server.base_url),
        )
