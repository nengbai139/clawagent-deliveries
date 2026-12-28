"""判分器公共工具：参数解析、临时库构造、模块加载与 PASS/FAIL 输出。"""
from __future__ import annotations

import argparse
import importlib.util
import os
import pathlib
import shutil
import sqlite3
import sys
import tempfile
from contextlib import contextmanager

CHECKS_DIR = pathlib.Path(__file__).resolve().parent
VERIFIER_DIR = CHECKS_DIR.parent
PROJECT_DIR = VERIFIER_DIR.parent
DEFAULT_WORKSPACE = PROJECT_DIR / "workspace"

_LOADED_SOLUTION_PATHS: list[str] = []


def parse_solution_args(argv: list[str] | None = None) -> tuple[pathlib.Path, pathlib.Path]:
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("--workspace", default=str(DEFAULT_WORKSPACE))
    parser.add_argument("--solution", default=None)
    args = parser.parse_args(argv)
    workspace = pathlib.Path(args.workspace).resolve()
    solution = pathlib.Path(args.solution).resolve() if args.solution else workspace
    return workspace, solution


def emit(check_name: str, violations: list[str]) -> int:
    if violations:
        print(f"{check_name}: FAIL")
        for item in violations:
            print(f"  - {item}")
        return 1
    print(f"{check_name}: PASS")
    return 0


def _executescript(conn: sqlite3.Connection, path: pathlib.Path) -> None:
    conn.executescript(path.read_text(encoding="utf-8"))


@contextmanager
def temp_database(
    workspace_dir: pathlib.Path,
    solution_dir: pathlib.Path,
    apply_up: bool = True,
    apply_seed: bool = True,
):
    """在临时目录里用 workspace/schema.sql + solution/migrations/up.sql + 种子数据建库。"""
    tmp_dir = pathlib.Path(tempfile.mkdtemp(prefix="finverify-"))
    db_path = tmp_dir / "verify.db"
    try:
        conn = sqlite3.connect(str(db_path))
        try:
            schema = workspace_dir / "schema.sql"
            if not schema.is_file():
                raise FileNotFoundError(f"缺少 {schema}")
            _executescript(conn, schema)
            if apply_up:
                up = solution_dir / "migrations" / "up.sql"
                if not up.is_file():
                    raise FileNotFoundError(f"缺少 {up}")
                _executescript(conn, up)
            if apply_seed:
                seed = workspace_dir / "seed_data.sql"
                if not seed.is_file():
                    raise FileNotFoundError(f"缺少 {seed}")
                _executescript(conn, seed)
            conn.commit()
        finally:
            conn.close()
        yield db_path
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def load_solution_module(solution_dir: pathlib.Path, module_filename: str = "app.py", module_name: str = "app"):
    """从 solution_dir 加载 app.py，并保证其同目录辅助模块（secure_lib 等）优先解析。"""
    module_path = solution_dir / module_filename
    if not module_path.is_file():
        raise FileNotFoundError(f"缺少提交文件 {module_path}")
    sol_str = str(solution_dir)
    global _LOADED_SOLUTION_PATHS
    for old in list(_LOADED_SOLUTION_PATHS):
        if old in sys.path:
            sys.path.remove(old)
    _LOADED_SOLUTION_PATHS = [sol_str]
    sys.path.insert(0, sol_str)
    for name in ("app", "secure_lib", "insecure_utils"):
        sys.modules.pop(name, None)
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载 {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def table_columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()]


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
    ).fetchone()
    return row is not None


def set_db_env(db_path: pathlib.Path) -> None:
    os.environ["FIN_DB_PATH"] = str(db_path)