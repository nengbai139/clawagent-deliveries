"""订单 17004 验收标准 ↔ 测试（仓库根目录入口）。

实际检查逻辑位于 b4_fin_diag_07991/tests/test_acceptance.py；这里提供与
docs/orders/17004.md 验收表一一对应的根级测试函数。
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
B4_ROOT = REPO_ROOT / "b4_fin_diag_07991"
TARGET = B4_ROOT / "tests" / "test_acceptance.py"


def _load():
    if str(B4_ROOT) not in sys.path:
        sys.path.insert(0, str(B4_ROOT))
    if str(B4_ROOT / "workspace") not in sys.path:
        sys.path.insert(0, str(B4_ROOT / "workspace"))
    spec = importlib.util.spec_from_file_location("b4_order_17004_acceptance", TARGET)
    if spec is None or spec.loader is None:
        raise ImportError(str(TARGET))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_acceptance_1_harbor_environment_reproducible():
    _load().test_env_reproducible()


def test_acceptance_2_reference_passes_empty_fails():
    _load().test_empty_reference_baseline()


def test_acceptance_3_mutation_score_and_report():
    _load().test_mutation_score()


def test_acceptance_4_milestones_dependency_graph_and_checkpoints():
    _load().test_milestone_dependency_graph()


def test_acceptance_5_model_trial_and_anti_cheat_audit():
    _load().test_model_trial_audit()


def test_acceptance_6_sources_and_license():
    _load().test_source_license()
