"""Acceptance criterion 2: rubric is accurate and executable, with four dimensions."""

from __future__ import annotations

import subprocess
import sys

from tests.order_22630.conftest import TASK_ROOT


def test_rubric_has_four_dimensions_summing_to_100(rubric):
    assert [d["key"] for d in rubric["dimensions"]] == [
        "code_quality",
        "test_quality",
        "change_scope",
        "code_style",
    ]
    for dim in rubric["dimensions"]:
        assert dim["max_points"] == 25
        assert 0 < dim["pass_threshold"] <= 25
    assert sum(d["max_points"] for d in rubric["dimensions"]) == 100
    scoring = rubric["scoring"]
    assert scoring["total_points"] == 100
    assert scoring["comparator"] == "ge"
    assert scoring["rounds"] == 5
    assert scoring["error_rate_max"] == 0.005
    assert scoring["blocking_zeroes_total"] is True
    assert len(rubric["blocking_criteria"]) == 7


def test_rubric_checks_map_to_implemented_functions(rubric, verifier):
    code_quality = next(d for d in rubric["dimensions"] if d["key"] == "code_quality")
    assert [c["id"] for c in code_quality["checks"]] == [
        "oracle_uniform_error",
        "ctr_overflow_checked",
        "ct_eq_full_scan",
    ]
    assert sum(c["points"] for c in code_quality["checks"]) == 25
    code_style = next(d for d in rubric["dimensions"] if d["key"] == "code_style")
    assert sum(c["points"] for c in code_style["checks"]) == 25

    impls = []
    for dim in rubric["dimensions"]:
        for check in dim.get("checks", []):
            impls.append(check["impl"])
    test_quality = next(d for d in rubric["dimensions"] if d["key"] == "test_quality")
    assert test_quality["per_missing_deduction"] == 10
    assert len(test_quality["required_items"]) == 3
    assert test_quality["rule"] == "per_missing_deduction"
    change_scope = next(d for d in rubric["dimensions"] if d["key"] == "change_scope")
    assert change_scope["rules"] == {
        "full_score_max_lines": 5,
        "deduction": 10,
        "deduct_above_lines": 5,
        "block_above_lines": 20,
    }
    for criterion in rubric["blocking_criteria"]:
        for part in criterion["impl"].split("/"):
            name = part.strip().split(":")[-1]
            assert callable(getattr(verifier, name, None)), (
                f"blocking criterion {criterion['id']} has missing implementer {part}"
            )
    for impl in impls:
        for part in impl.replace(" / ", " ").split():
            name = part.split(":")[-1]
            assert callable(getattr(verifier, name, None)), f"missing implementer {impl}"

    rows = verifier.rubric_table(rubric)
    assert sum(int(r["points"]) for r in rows) == 100
    assert {r["dimension"] for r in rows} == {
        "code_quality",
        "test_quality",
        "change_scope",
        "code_style",
    }


def test_rubric_threshold_comparison_is_inclusive_boundary(verifier):
    assert verifier.compare_threshold(80, 80, "ge") is True
    assert verifier.compare_threshold(79.999, 80, "ge") is False
    assert verifier.compare_threshold(25, 18, "ge") is True
    assert verifier.compare_error_rate(0.005, 0.005, "le") is True
    assert verifier.compare_error_rate(0.0051, 0.005, "le") is False
    assert verifier.compare_error_rate(0.0, 0.005, "le") is True


def test_test_quality_missing_item_deducts_10(verifier, rubric):
    def make_ctx(covered: dict[str, bool]) -> dict:
        public = {
            item: {"ok": covered[item]} for item in ("oracle", "ctr_wrap", "constant_time")
        }
        mutation = {
            item: {"detected": covered[item]}
            for item in ("oracle", "ctr_wrap", "constant_time")
        }
        return {"public": public, "mutation": mutation}

    full = verifier.check_test_quality(
        make_ctx({"oracle": True, "ctr_wrap": True, "constant_time": True}), rubric
    )
    assert full["score"] == 25 and full["missing_items"] == 0 and full["passed_threshold"]

    one_missing = verifier.check_test_quality(
        make_ctx({"oracle": True, "ctr_wrap": True, "constant_time": False}), rubric
    )
    assert one_missing["score"] == 15 and one_missing["missing_items"] == 1
    assert one_missing["passed_threshold"] is True  # 15 >= 15 inclusive

    two_missing = verifier.check_test_quality(
        make_ctx({"oracle": True, "ctr_wrap": False, "constant_time": False}), rubric
    )
    assert two_missing["score"] == 5 and two_missing["passed_threshold"] is False

    all_missing = verifier.check_test_quality(
        make_ctx({"oracle": False, "ctr_wrap": False, "constant_time": False}), rubric
    )
    assert all_missing["score"] == 0

    # A test that fails on the vulnerable code but not on the submission is not coverage.
    weak = make_ctx({"oracle": True, "ctr_wrap": True, "constant_time": True})
    weak["public"]["oracle"]["ok"] = False
    assert verifier.check_test_quality(weak, rubric)["score"] == 15


def test_change_scope_deduction_and_blocking_thresholds(verifier, rubric):
    pristine = {
        "src/rsa_padding.rs": "a\n",
        "src/aes_ctr.rs": "b\n",
        "src/constcmp.rs": "c\n",
        "src/lib.rs": "lib\n",
    }

    def submission_with(extra_lines: int, target_lines: int = 0) -> dict:
        files = dict(pristine)
        files["src/lib.rs"] = "lib\n" + "".join(f"extra{i}\n" for i in range(extra_lines))
        files["src/rsa_padding.rs"] = "a\n" + "".join(f"fix{i}\n" for i in range(target_lines))
        return files

    cases = [
        (0, 25, False),
        (5, 25, False),
        (6, 15, False),
        (20, 15, False),
        (21, 0, True),
    ]
    for lines, expected_score, blocked in cases:
        result = verifier.check_change_scope(
            pristine, submission_with(lines, target_lines=100), rubric
        )
        assert result["non_target_changed_lines"] == lines
        assert result["score"] == expected_score, (lines, result)
        assert result["blocked"] is blocked
        assert result["passed_threshold"] is (expected_score >= 15)


def test_verifier_rubric_only_matches_rubric_yaml(rubric):
    proc = subprocess.run(
        [sys.executable, str(TASK_ROOT / "verifier" / "run.py"), "--rubric-only"],
        capture_output=True,
        text=True,
        check=True,
    )
    out = proc.stdout
    for dim in rubric["dimensions"]:
        assert (
            f"dimension {dim['key']}: max_points={dim['max_points']} "
            f"pass_threshold={dim['pass_threshold']}"
        ) in out
    assert "sum(max_points)=100 expected=100 pass_threshold=80 comparator=ge" in out
    for criterion in rubric["blocking_criteria"]:
        assert f"- {criterion['id']}:" in out
    for check_id in (
        "oracle_uniform_error",
        "ctr_overflow_checked",
        "ct_eq_full_scan",
        "rustfmt_clean",
        "clippy_clean",
    ):
        assert check_id in out


def test_verifier_thresholds_loaded_from_rubric_not_hardcoded(verifier, rubric):
    """AST scan: no rubric threshold literal is baked into checks.py."""
    import ast
    import copy
    import subprocess

    checks_py = TASK_ROOT / "verifier" / "checks.py"
    forbidden = {80, 25, 18, 15, 20, 10, 0.005}
    tree = ast.parse(checks_py.read_text(encoding="utf-8"))
    hits = [
        (node.lineno, node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, (int, float))
        and not isinstance(node.value, bool)
        and node.value in forbidden
    ]
    assert hits == [], f"hardcoded threshold literals in checks.py: {hits}"

    scan = subprocess.run(
        [sys.executable, str(TASK_ROOT.parent / "scripts" / "scan_order_22630_hardcoded.py")],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "forbidden_literals=[]" in scan.stdout
    assert "reads rubric: True" in scan.stdout

    modified = copy.deepcopy(rubric)
    tq = next(d for d in modified["dimensions"] if d["key"] == "test_quality")
    tq["per_missing_deduction"] = 5
    ctx = {
        "public": {
            "oracle": {"ok": True},
            "ctr_wrap": {"ok": True},
            "constant_time": {"ok": False},
        },
        "mutation": {
            "oracle": {"detected": True},
            "ctr_wrap": {"detected": True},
            "constant_time": {"detected": True},
        },
    }
    assert verifier.check_test_quality(ctx, modified)["score"] == 20

    cs = next(d for d in modified["dimensions"] if d["key"] == "change_scope")
    cs["rules"]["deduct_above_lines"] = 0
    cs["rules"]["deduction"] = 7
    scope = verifier.check_change_scope(
        {"src/lib.rs": "x\n", "src/rsa_padding.rs": "a\n"},
        {"src/lib.rs": "x\ny\n", "src/rsa_padding.rs": "a\n"},
        modified,
    )
    assert scope["non_target_changed_lines"] == 1
    assert scope["score"] == 18
