"""pytest 共享配置：按 TENSORGRAPH_SRC_DIR 解析待测 TensorGraph 源码目录。"""

from __future__ import annotations

import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASE_SRC = ROOT / "environment" / "src"


def _materialize() -> Path:
    """解析待测源码目录；若只给出补丁文件则叠加到 environment/src 的临时副本上。"""
    raw = os.environ.get("TENSORGRAPH_SRC_DIR", "reference_solution/src")
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = (ROOT / candidate).resolve()
    if not candidate.is_dir():
        raise RuntimeError(f"TensorGraph src dir not found: {candidate}")
    if (
        candidate.name == "src"
        and (candidate / "tensor.py").is_file()
        and (candidate / "__init__.py").is_file()
    ):
        return candidate
    overlay = Path(tempfile.mkdtemp(prefix="tensorgraph_")) / "src"
    overlay.mkdir(parents=True)
    atexit.register(shutil.rmtree, overlay.parent, True)
    for item in sorted(BASE_SRC.glob("*.py")):
        shutil.copy2(item, overlay / item.name)
    for item in sorted(candidate.glob("*.py")):
        shutil.copy2(item, overlay / item.name)
    return overlay


SRC_DIR = _materialize()
os.environ["TENSORGRAPH_SRC_DIR"] = str(SRC_DIR)
if str(SRC_DIR.parent) not in sys.path:
    sys.path.insert(0, str(SRC_DIR.parent))


@pytest.fixture(scope="session")
def tg():
    """导入并返回待测的 src 包（TensorGraph 框架）。"""
    import src

    return src


@pytest.fixture(scope="session")
def src_dir() -> Path:
    """返回本次运行实际使用的源码目录。"""
    return SRC_DIR
