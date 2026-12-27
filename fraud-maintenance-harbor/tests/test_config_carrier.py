"""Configuration-carrier proof via AST scan (no hardcoded rule thresholds)."""
from __future__ import annotations

import ast

from tests import dbutil

ROOT = dbutil.ROOT
ENGINE = ROOT / "solution" / "scoring_engine.py"
SEED = ROOT / "env" / "seed.py"
MAX_AMOUNT = 9223372036854775807


def _module_constants(tree: ast.Module) -> dict:
    constants = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    try:
                        constants[target.id] = ast.literal_eval(node.value)
                    except Exception:
                        continue
    return constants


def _all_numeric_literals(tree: ast.Module) -> set:
    values = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            values.add(node.value)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant):
            if isinstance(node.operand.value, (int, float)):
                values.add(-node.operand.value)
    return values


def _seed_rule_bounds() -> set:
    seed_tree = ast.parse(SEED.read_text(encoding="utf-8"))
    for node in seed_tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "RULES" for t in node.targets
        ):
            rules = ast.literal_eval(node.value)
            break
    else:
        raise AssertionError("RULES not found in env/seed.py")
    bounds = set()
    for _rid, _name, _channel, lo, hi, _weight, _active, _version in rules:
        for value in (lo, hi):
            if value not in (0, MAX_AMOUNT):
                bounds.add(value)
    assert bounds
    return bounds


def test_rule_thresholds_not_hardcoded_ast():
    engine_source = ENGINE.read_text(encoding="utf-8")
    engine_tree = ast.parse(engine_source)
    literals = _all_numeric_literals(engine_tree)
    seed_bounds = _seed_rule_bounds()
    assert literals.isdisjoint(seed_bounds), (
        f"rule threshold literals found in scoring_engine.py: {sorted(literals & seed_bounds)}"
    )
    assert "FROM rules WHERE active = 1" in engine_source
    # Rules come from the DB at runtime, so a threshold update takes effect
    # without editing code (also exercised by test_rule_threshold_boundaries).
    assert "HISTORY_AMOUNT_THRESHOLD_CENTS" in engine_source


def test_feature_policy_constants_named_at_module_level():
    tree = ast.parse(ENGINE.read_text(encoding="utf-8"))
    constants = _module_constants(tree)
    expected = {
        "DECISION_THRESHOLD": 60,
        "MAX_RISK_SCORE": 100,
        "HISTORY_WINDOW_HOURS": 24,
        "HISTORY_COUNT_THRESHOLD": 10,
        "HISTORY_COUNT_WEIGHT": 20,
        "DISTINCT_DEVICE_THRESHOLD": 3,
        "DISTINCT_DEVICE_WEIGHT": 15,
        "DISTINCT_MERCHANT_THRESHOLD": 5,
        "DISTINCT_MERCHANT_WEIGHT": 10,
        "HISTORY_AMOUNT_THRESHOLD_CENTS": 5_000_000,
        "HISTORY_AMOUNT_WEIGHT": 15,
    }
    for name, value in expected.items():
        assert constants.get(name) == value, f"{name} expected {value}, got {constants.get(name)}"
    aggregate = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "aggregate_risk"
    )
    inline = _all_numeric_literals(ast.Module(body=aggregate.body, type_ignores=[]))
    assert inline <= {0, 1}, f"policy threshold inlined in aggregate_risk: {sorted(inline)}"
