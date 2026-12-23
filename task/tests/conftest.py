"""pytest 公共夹具。

- 每个测试用独立临时 SQLite 文件（全新空库）先跑迁移再测试；
- 被测实现由环境变量 `EMR_SOLUTION_MODULE` 决定：
  默认 `reference.solution`；空提交为 `task.empty_submission`；
  基线模型试做可用任意 PYTHONPATH 下的包；
- StatementCounter 用于统计每条 SQL 执行次数（验证批量 IN / N+1）。
"""

from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from task.config import Settings, load_settings  # noqa: E402
from task.db import build_engine  # noqa: E402
from task.migrations.runner import run_up  # noqa: E402
from task.tests.support import insert_perf_dataset  # noqa: E402

DEFAULT_SOLUTION_MODULE = "reference.solution"


def current_solution_module_name() -> str:
    return os.getenv("EMR_SOLUTION_MODULE", DEFAULT_SOLUTION_MODULE)


def _load_solution(module_name: str) -> SimpleNamespace:
    package = importlib.import_module(module_name)
    return SimpleNamespace(
        name=module_name,
        package=package,
        query_path=importlib.import_module(f"{module_name}.query_path"),
        cache_layer=importlib.import_module(f"{module_name}.cache_layer"),
        api=importlib.import_module(f"{module_name}.api"),
    )


@pytest.fixture(scope="session")
def solution() -> SimpleNamespace:
    return _load_solution(current_solution_module_name())


@pytest.fixture()
def settings() -> Settings:
    return load_settings()


@pytest.fixture()
def fresh_url(tmp_path: Path) -> str:
    return f"sqlite+pysqlite:///{tmp_path / 'fresh_empty.db'}"


@pytest.fixture()
def fresh_engine(fresh_url: str):
    engine = build_engine(fresh_url)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def db_engine(tmp_path: Path):
    url = f"sqlite+pysqlite:///{tmp_path / 'emr_test.db'}"
    engine = build_engine(url)
    run_up(engine, seed=True)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture(scope="module")
def perf_engine(tmp_path_factory):
    path = tmp_path_factory.mktemp("perf") / "perf.db"
    engine = build_engine(f"sqlite+pysqlite:///{path}")
    run_up(engine, seed=False)
    insert_perf_dataset(engine)
    try:
        yield engine
    finally:
        engine.dispose()


class StatementCounter:
    def __init__(self, engine) -> None:
        self.engine = engine
        self.count = 0
        self.statements: list[str] = []
        self.parameter_counts: list[int] = []

        def _before(conn, cursor, statement, parameters, context, executemany):
            self.count += 1
            self.statements.append(statement)
            if isinstance(parameters, (tuple, list)):
                self.parameter_counts.append(len(parameters))
            else:
                self.parameter_counts.append(1)

        self._listener = _before
        event.listen(engine, "before_cursor_execute", _before)

    def reset(self) -> None:
        self.count = 0
        self.statements.clear()
        self.parameter_counts.clear()

    def close(self) -> None:
        event.remove(self.engine, "before_cursor_execute", self._listener)


@pytest.fixture()
def counter(db_engine):
    c = StatementCounter(db_engine)
    try:
        yield c
    finally:
        c.close()


def make_client(engine, solution_obj, cache=None, settings_obj=None) -> TestClient:
    app = solution_obj.api.create_app(
        engine=engine, cache=cache, settings=settings_obj
    )
    return TestClient(app)


@pytest.fixture()
def client(db_engine, solution, settings):
    return make_client(db_engine, solution, settings_obj=settings)
