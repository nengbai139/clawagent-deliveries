"""test/ 共享夹具：分别为参考解与初始 workspace 启动独立服务。"""

from __future__ import annotations

import pytest

from verifier import checks, mock_client


@pytest.fixture(scope="module")
def reference_ctx(tmp_path_factory):
    work = tmp_path_factory.mktemp("b5-ref")
    root = mock_client.materialize_candidate(mock_client.REFERENCE_DIR, work / "solution")
    db_path = work / "members.db"
    with mock_client.ServerProcess(root, db_path) as server:
        yield checks.Context(
            candidate_root=mock_client.REFERENCE_DIR,
            root=root,
            db_path=db_path,
            client=mock_client.MockClient(server.base_url),
        )


@pytest.fixture(scope="module")
def workspace_ctx(tmp_path_factory):
    work = tmp_path_factory.mktemp("b5-workspace")
    root = mock_client.materialize_candidate(mock_client.WORKSPACE_DIR, work / "solution")
    db_path = work / "members.db"
    with mock_client.ServerProcess(root, db_path) as server:
        yield checks.Context(
            candidate_root=mock_client.WORKSPACE_DIR,
            root=root,
            db_path=db_path,
            client=mock_client.MockClient(server.base_url),
        )
