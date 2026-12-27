from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SOLUTION_DIR = Path(os.environ.get("SOLUTION_DIR", str(ROOT / "solution"))).resolve()
SEED_PATH = ROOT / "environment" / "seed_data.json"


def _load_solution_module(name: str):
    path = SOLUTION_DIR / f"{name}.py"
    if not path.is_file():
        raise FileNotFoundError(f"solution module not found: {path}")
    module_name = f"_solution_{name}_{abs(hash(str(path)))}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load solution module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def migrate_mod():
    return _load_solution_module("migrate")


@pytest.fixture(scope="session")
def pipeline_mod():
    return _load_solution_module("pipeline")


@pytest.fixture(scope="session")
def seed_path() -> Path:
    return SEED_PATH


@pytest.fixture(scope="session")
def seed_data() -> dict:
    return json.loads(SEED_PATH.read_text(encoding="utf-8"))
