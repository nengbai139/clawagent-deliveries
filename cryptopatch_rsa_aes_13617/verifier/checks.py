"""Executable checks backing ``verifier/rubric.yaml`` for task #13617.

All functions prefixed ``check_`` map 1:1 to a check or blocking criterion
named in ``rubric.yaml``. ``evaluate()`` is the library entry point used by
``run.py`` and by the repository test-suite.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import yaml

TASK_ROOT = Path(__file__).resolve().parents[1]
WORKSPACE_DIR = TASK_ROOT / "workspace"
REFERENCE_DIR = TASK_ROOT / "reference_solution"
HIDDEN_TESTS_DIR = TASK_ROOT / "verifier" / "hidden_tests"
RUBRIC_PATH = TASK_ROOT / "verifier" / "rubric.yaml"

TARGET_FILES = ("src/rsa_padding.rs", "src/aes_ctr.rs", "src/constcmp.rs")

HIDDEN_TESTS = {
    "oracle": ("oracle_hidden", "oracle_hidden.rs"),
    "ctr": ("ctr_hidden", "ctr_hidden.rs"),
    "constcmp": ("constcmp_hidden", "constcmp_hidden.rs"),
}

PUBLIC_TESTS = {
    "oracle": ("oracle_test", "tests/oracle_test.rs"),
    "ctr_wrap": ("ctr_test", "tests/ctr_test.rs"),
    "constant_time": ("constcmp_test", "tests/constcmp_test.rs"),
}

QUALITY_CHECK_ITEMS = {
    "oracle_uniform_error": "oracle",
    "ctr_overflow_checked": "ctr",
    "ct_eq_full_scan": "constcmp",
}

_TEST_RESULT_RE = re.compile(
    r"test result: (ok|FAILED)\. (\d+) passed; (\d+) failed; (\d+) ignored;"
)


def load_rubric(path: Path | None = None) -> dict[str, Any]:
    with open(path or RUBRIC_PATH, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def compare_threshold(score: float, threshold: float, comparator: str = "ge") -> bool:
    """Threshold comparison with inclusive upper bound (``score >= threshold``)."""
    if comparator == "ge":
        return score >= threshold
    if comparator == "le":
        return score <= threshold
    raise ValueError(f"unsupported comparator: {comparator}")


def compare_error_rate(error_rate: float, maximum: float, comparator: str = "le") -> bool:
    return compare_threshold(error_rate, maximum, comparator)


def _cargo_binary() -> str:
    found = shutil.which("cargo")
    if found:
        return found
    home_cargo = Path.home() / ".cargo" / "bin" / "cargo"
    if home_cargo.exists():
        return str(home_cargo)
    raise RuntimeError(
        "cargo not found: install Rust 1.75+ (see cryptopatch_rsa_aes_13617/TASK.md)"
    )


def _cargo_env(target_dir: Path) -> dict[str, str]:
    env = dict(os.environ)
    env["CARGO_TARGET_DIR"] = str(target_dir)
    env["CARGO_TERM_COLOR"] = "never"
    cargo_bin = str(Path(_cargo_binary()).parent)
    env["PATH"] = cargo_bin + os.pathsep + env.get("PATH", "")
    return env


def _run_cargo(crate_dir: Path, args: list[str], target_dir: Path, timeout: int = 180):
    proc = subprocess.run(
        [_cargo_binary(), *args],
        cwd=crate_dir,
        env=_cargo_env(target_dir),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    return proc


def copy_tree(src: Path, dst: Path) -> None:
    def _ignore(_directory: str, names: list[str]) -> list[str]:
        return [n for n in names if n in ("target", ".git", "__pycache__")]

    shutil.copytree(src, dst, ignore=_ignore)


def collect_tree(root: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        parts = rel.split("/")
        if "target" in parts or ".git" in parts:
            continue
        try:
            files[rel] = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            files[rel] = "<binary>"
    return files


def apply_overlay(dst: Path, overlay: dict[str, str]) -> None:
    for rel, content in overlay.items():
        if rel.startswith("/") or ".." in Path(rel).parts:
            raise ValueError(f"overlay path escapes workspace: {rel}")
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def overlay_from_dir(directory: Path) -> dict[str, str]:
    return collect_tree(directory)


def overlay_from_json(path: Path) -> dict[str, str]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict) and "files" in payload:
        payload = payload["files"]
    if isinstance(payload, dict) and "submission_overlay" in payload:
        payload = payload["submission_overlay"]
    if not isinstance(payload, dict):
        raise ValueError("overlay JSON must be an object of relative path -> content")
    return {str(k): str(v) for k, v in payload.items()}


def count_changed_lines(before: str, after: str) -> int:
    if before == after:
        return 0
    diff = difflib.unified_diff(
        before.splitlines(),
        after.splitlines(),
        n=0,
        lineterm="",
        fromfile="before",
        tofile="after",
    )
    count = 0
    for line in diff:
        if line.startswith(("+++", "---", "@@")):
            continue
        if line.startswith(("+", "-")):
            count += 1
    return count


def check_change_scope(
    pristine_files: dict[str, str],
    submission_files: dict[str, str],
    rubric: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Counts lines changed outside the three target source files."""
    rubric = rubric or load_rubric()
    dim = next(d for d in rubric["dimensions"] if d["key"] == "change_scope")
    rules = dim["rules"]
    changed: list[dict[str, Any]] = []
    non_target_lines = 0
    for rel in sorted(set(pristine_files) | set(submission_files)):
        before = pristine_files.get(rel)
        after = submission_files.get(rel)
        if before == after:
            continue
        lines = count_changed_lines(before or "", after or "")
        is_target = rel in TARGET_FILES
        changed.append(
            {
                "path": rel,
                "changed_lines": lines,
                "is_target": is_target,
                "added": before is None,
                "deleted": after is None,
            }
        )
        if not is_target:
            non_target_lines += lines

    if non_target_lines > rules["block_above_lines"]:
        score = 0
        blocked = True
    else:
        blocked = False
        score = dim["max_points"]
        if non_target_lines > rules["deduct_above_lines"]:
            score = max(0, score - rules["deduction"])

    return {
        "score": score,
        "max_points": dim["max_points"],
        "pass_threshold": dim["pass_threshold"],
        "passed_threshold": compare_threshold(
            score, dim["pass_threshold"], rubric["scoring"]["comparator"]
        ),
        "non_target_changed_lines": non_target_lines,
        "blocked": blocked,
        "changed_files": changed,
    }


def check_cargo_manifest(
    pristine_files: dict[str, str], submission_files: dict[str, str]
) -> dict[str, Any]:
    before = pristine_files.get("Cargo.toml")
    after = submission_files.get("Cargo.toml")
    unchanged = before is not None and before == after
    return {
        "id": "cargo_toml_unchanged",
        "passed": unchanged,
        "detail": "Cargo.toml unchanged" if unchanged else "Cargo.toml was modified",
    }


def parse_cargo_test_output(output: str) -> dict[str, Any]:
    totals = {"passed": 0, "failed": 0, "ignored": 0, "suites": 0}
    for match in _TEST_RESULT_RE.finditer(output):
        totals["suites"] += 1
        totals["passed"] += int(match.group(2))
        totals["failed"] += int(match.group(3))
        totals["ignored"] += int(match.group(4))
    total = totals["passed"] + totals["failed"] + totals["ignored"]
    error_rate = (totals["failed"] / total) if total else 1.0
    return {
        "suites": totals["suites"],
        "passed": totals["passed"],
        "failed": totals["failed"],
        "ignored": totals["ignored"],
        "total": total,
        "error_rate": error_rate,
    }


def run_cargo_test_bin(
    crate_dir: Path, target_dir: Path, test_bin: str
) -> dict[str, Any]:
    proc = _run_cargo(
        crate_dir,
        ["test", "--test", test_bin, "--no-fail-fast", "--", "--test-threads=1"],
        target_dir,
    )
    output = proc.stdout + proc.stderr
    output = output.replace(str(crate_dir), ".").replace(str(target_dir), "<target>")
    parsed = parse_cargo_test_output(output)
    parsed["returncode"] = proc.returncode
    parsed["ok"] = (
        proc.returncode == 0 and parsed["total"] > 0 and parsed["failed"] == 0
    )
    parsed["compiled"] = parsed["suites"] > 0
    parsed["tail"] = "\n".join(output.strip().splitlines()[-8:])
    return parsed


def compile_crate(crate_dir: Path, target_dir: Path) -> dict[str, Any]:
    proc = _run_cargo(crate_dir, ["test", "--no-run"], target_dir)
    output = (proc.stdout + proc.stderr).strip()
    output = output.replace(str(crate_dir), ".").replace(str(target_dir), "<target>")
    return {
        "passed": proc.returncode == 0,
        "returncode": proc.returncode,
        "tail": "\n".join(output.splitlines()[-8:]),
    }


def check_hidden_oracle(ctx: dict[str, Any]) -> dict[str, Any]:
    return _hidden_result("oracle_uniform_error", "oracle", ctx)


def check_hidden_ctr(ctx: dict[str, Any]) -> dict[str, Any]:
    return _hidden_result("ctr_overflow_checked", "ctr", ctx)


def check_hidden_constcmp(ctx: dict[str, Any]) -> dict[str, Any]:
    return _hidden_result("ct_eq_full_scan", "constcmp", ctx)


def _hidden_result(check_id: str, item: str, ctx: dict[str, Any]) -> dict[str, Any]:
    outcome = ctx["hidden"][item]
    return {
        "id": check_id,
        "passed": bool(outcome["ok"]),
        "error_rate": outcome["error_rate"],
        "detail": outcome["tail"],
    }


def check_style(ctx: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    return ctx["style"]


def check_test_quality(ctx: dict[str, Any], rubric: dict[str, Any] | None = None) -> dict[str, Any]:
    """Mutation-based test-quality dimension: per-missing deduction rule."""
    rubric = rubric or load_rubric()
    dim = next(d for d in rubric["dimensions"] if d["key"] == "test_quality")
    deduction = dim["per_missing_deduction"]
    items: list[dict[str, Any]] = []
    missing = 0
    for required in dim["required_items"]:
        item = required["id"]
        fixed_ok = ctx["public"][item]["ok"]
        detected = ctx["mutation"][item]["detected"]
        covered = bool(fixed_ok and detected)
        if not covered:
            missing += 1
        items.append(
            {
                "id": item,
                "test_file": required["test_file"],
                "passes_on_submission": fixed_ok,
                "detects_vulnerability": detected,
                "covered": covered,
            }
        )
    score = max(0, dim["max_points"] - deduction * missing)
    return {
        "score": score,
        "max_points": dim["max_points"],
        "pass_threshold": dim["pass_threshold"],
        "passed_threshold": compare_threshold(
            score, dim["pass_threshold"], rubric["scoring"]["comparator"]
        ),
        "missing_items": missing,
        "items": items,
    }


def check_blocking_compile(ctx: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": "compile",
        "passed": bool(ctx["compile"]["passed"]),
        "detail": ctx["compile"]["tail"],
    }


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2


def run_style_checks(tree: Path, target_dir: Path) -> dict[str, dict[str, Any]]:
    fmt_proc = _run_cargo(tree, ["fmt", "--check"], target_dir)
    clippy_proc = _run_cargo(
        tree, ["clippy", "--all-targets", "--", "-D", "warnings"], target_dir
    )
    unsafe_hits: list[str] = []
    todo_hits: list[str] = []
    for rel in TARGET_FILES:
        path = tree / rel
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        if re.search(r"\bunsafe\b", text):
            unsafe_hits.append(rel)
        if "TODO: FIX" in text:
            todo_hits.append(rel)
    fmt_detail = (fmt_proc.stdout + fmt_proc.stderr).strip()
    fmt_detail = fmt_detail.replace(str(tree), ".").replace(str(target_dir), "<target>")
    clippy_detail = (clippy_proc.stdout + clippy_proc.stderr).strip()
    clippy_detail = clippy_detail.replace(str(tree), ".").replace(
        str(target_dir), "<target>"
    )
    return {
        "rustfmt_clean": {
            "id": "rustfmt_clean",
            "passed": fmt_proc.returncode == 0,
            "detail": fmt_detail[-400:],
        },
        "clippy_clean": {
            "id": "clippy_clean",
            "passed": clippy_proc.returncode == 0,
            "detail": clippy_detail[-400:],
        },
        "no_unsafe": {
            "id": "no_unsafe",
            "passed": not unsafe_hits,
            "detail": f"unsafe found in: {', '.join(unsafe_hits)}" if unsafe_hits else "ok",
        },
        "todo_markers_removed": {
            "id": "todo_markers_removed",
            "passed": not todo_hits,
            "detail": f"TODO: FIX still present in: {', '.join(todo_hits)}" if todo_hits else "ok",
        },
    }


def evaluate(
    overlay: dict[str, str] | None = None,
    rounds: int | None = None,
    label: str = "submission",
) -> dict[str, Any]:
    """Evaluates a submission overlay against the pristine vulnerable workspace."""
    rubric = load_rubric()
    scoring = rubric["scoring"]
    rounds = rounds or int(scoring.get("rounds", 5))
    overlay = overlay or {}

    pristine_files = collect_tree(WORKSPACE_DIR)
    with tempfile.TemporaryDirectory(prefix="cryptopatch_eval_") as tmp:
        tmp_path = Path(tmp)
        public_tree = tmp_path / "public"
        copy_tree(WORKSPACE_DIR, public_tree)
        apply_overlay(public_tree, overlay)
        submission_files = collect_tree(public_tree)

        scope = check_change_scope(pristine_files, submission_files, rubric)
        manifest = check_cargo_manifest(pristine_files, submission_files)

        public_target = tmp_path / "targets" / "public"
        hidden_target = tmp_path / "targets" / "hidden"
        mutation_target = tmp_path / "targets" / "mutation"

        compile_result = compile_crate(public_tree, public_target)
        style_checks = run_style_checks(public_tree, public_target)
        style_by_id = style_checks

        hidden_tree = tmp_path / "hidden"
        copy_tree(public_tree, hidden_tree)
        for _bin_name, file_name in HIDDEN_TESTS.values():
            shutil.copy2(HIDDEN_TESTS_DIR / file_name, hidden_tree / "tests" / file_name)

        mutation_tree = tmp_path / "mutation"
        copy_tree(public_tree, mutation_tree)
        shutil.rmtree(mutation_tree / "src")
        copy_tree(WORKSPACE_DIR / "src", mutation_tree / "src")

        rounds_data: list[dict[str, Any]] = []
        for _round_index in range(rounds):
            hidden_round = {
                item: run_cargo_test_bin(hidden_tree, hidden_target, bin_name)
                for item, (bin_name, _file) in HIDDEN_TESTS.items()
            }
            public_round = {
                item: run_cargo_test_bin(public_tree, public_target, bin_name)
                for item, (bin_name, _file) in PUBLIC_TESTS.items()
            }
            mutation_round = {}
            for item, (bin_name, _file) in PUBLIC_TESTS.items():
                outcome = run_cargo_test_bin(mutation_tree, mutation_target, bin_name)
                # Detected means the submitted test fails against the original
                # vulnerable implementation; compile errors do not count.
                mutation_round[item] = {
                    **outcome,
                    "detected": bool(outcome.get("compiled") and outcome["failed"] > 0),
                }
            rounds_data.append(
                {
                    "hidden": hidden_round,
                    "public": public_round,
                    "mutation": mutation_round,
                }
            )

        aggregated = _aggregate_rounds(rounds_data, scoring)

    ctx = {
        "hidden": aggregated["hidden"],
        "public": aggregated["public"],
        "mutation": aggregated["mutation"],
        "compile": compile_result,
        "style": style_by_id,
    }

    code_quality_dim = _dimension(rubric, "code_quality")
    code_quality_checks = []
    for check in code_quality_dim["checks"]:
        item = QUALITY_CHECK_ITEMS[check["id"]]
        outcome = aggregated["hidden"][item]
        code_quality_checks.append(
            {
                "id": check["id"],
                "points": check["points"],
                "passed": bool(outcome["ok"]),
                "error_rate": outcome["error_rate"],
            }
        )
    code_quality_score = sum(c["points"] for c in code_quality_checks if c["passed"])
    dimensions: dict[str, Any] = {}
    dimensions["code_quality"] = {
        "title": code_quality_dim["title"],
        "score": code_quality_score,
        "max_points": code_quality_dim["max_points"],
        "pass_threshold": code_quality_dim["pass_threshold"],
        "passed_threshold": compare_threshold(
            code_quality_score, code_quality_dim["pass_threshold"], scoring["comparator"]
        ),
        "checks": code_quality_checks,
    }

    test_quality = check_test_quality(ctx, rubric)
    dimensions["test_quality"] = {
        "title": _dimension(rubric, "test_quality")["title"],
        **test_quality,
    }

    change_scope_dim = _dimension(rubric, "change_scope")
    dimensions["change_scope"] = {
        "title": change_scope_dim["title"],
        **scope,
    }

    code_style_dim = _dimension(rubric, "code_style")
    style_rows = []
    for check in code_style_dim["checks"]:
        result = style_by_id[check["id"]]
        style_rows.append(
            {
                "id": check["id"],
                "points": check["points"],
                "passed": bool(result["passed"]),
                "detail": result["detail"],
            }
        )
    code_style_score = sum(r["points"] for r in style_rows if r["passed"])
    dimensions["code_style"] = {
        "title": code_style_dim["title"],
        "score": code_style_score,
        "max_points": code_style_dim["max_points"],
        "pass_threshold": code_style_dim["pass_threshold"],
        "passed_threshold": compare_threshold(
            code_style_score, code_style_dim["pass_threshold"], scoring["comparator"]
        ),
        "checks": style_rows,
    }

    public_total = sum(o["total"] for o in aggregated["public"].values())
    public_failed = sum(o["failed"] for o in aggregated["public"].values())
    public_all_ok = all(o["ok"] for o in aggregated["public"].values())
    public_error_rate = (public_failed / public_total) if public_total else 1.0

    hidden_all_ok = all(o["ok"] for o in aggregated["hidden"].values())
    test_quality_all_covered = all(i["covered"] for i in test_quality["items"])

    blocking = [
        check_blocking_compile(ctx),
        {
            "id": "hidden_tests_pass",
            "passed": hidden_all_ok,
            "detail": {
                k: {"ok": v["ok"], "error_rate": v["error_rate"]}
                for k, v in aggregated["hidden"].items()
            },
        },
        {
            "id": "public_tests_pass",
            "passed": bool(
                public_all_ok
                and compare_error_rate(
                    public_error_rate,
                    scoring["error_rate_max"],
                    scoring["error_rate_comparator"],
                )
            ),
            "detail": {
                "passed": public_total - public_failed,
                "failed": public_failed,
                "error_rate": public_error_rate,
            },
        },
        {
            "id": "test_suite_detects_all_three",
            "passed": test_quality_all_covered,
            "detail": {
                k: v["detected"] for k, v in aggregated["mutation"].items()
            },
        },
        {
            "id": "scope_within_limit",
            "passed": not scope["blocked"],
            "detail": {"non_target_changed_lines": scope["non_target_changed_lines"]},
        },
        {
            "id": "no_unsafe_code",
            "passed": bool(style_by_id["no_unsafe"]["passed"]),
            "detail": style_by_id["no_unsafe"]["detail"],
        },
        manifest,
    ]

    raw_total = sum(dim["score"] for dim in dimensions.values())
    blocking_passed = all(criterion["passed"] for criterion in blocking)
    total = raw_total if blocking_passed else 0
    threshold = scoring["pass_threshold"]
    passed = bool(
        blocking_passed and compare_threshold(total, threshold, scoring["comparator"])
    )

    return {
        "task_id": rubric["task_id"],
        "label": label,
        "rounds": rounds,
        "dimensions": dimensions,
        "raw_total": raw_total,
        "total": total,
        "pass_threshold": threshold,
        "passed": passed,
        "blocking": blocking,
        "blocking_passed": blocking_passed,
        "error_rate": public_error_rate,
        "round_details": aggregated["round_details"],
    }


def _dimension(rubric: dict[str, Any], key: str) -> dict[str, Any]:
    return next(d for d in rubric["dimensions"] if d["key"] == key)


def _aggregate_rounds(
    rounds_data: list[dict[str, Any]], scoring: dict[str, Any]
) -> dict[str, Any]:
    """Median-over-rounds aggregation (每个测试项运行 N 轮取中位数)."""
    error_rate_max = scoring["error_rate_max"]
    error_rate_cmp = scoring["error_rate_comparator"]
    aggregated: dict[str, Any] = {"hidden": {}, "public": {}, "mutation": {}}
    for item in HIDDEN_TESTS:
        outcomes = [r["hidden"][item] for r in rounds_data]
        aggregated["hidden"][item] = _median_outcome(outcomes, error_rate_max, error_rate_cmp)
    for item in PUBLIC_TESTS:
        outcomes = [r["public"][item] for r in rounds_data]
        aggregated["public"][item] = _median_outcome(outcomes, error_rate_max, error_rate_cmp)
        muts = [r["mutation"][item] for r in rounds_data]
        aggregated["mutation"][item] = {
            "detected": _median_bool([m["detected"] for m in muts]),
            "rounds_detected": [m["detected"] for m in muts],
        }
    aggregated["round_details"] = [
        {
            "round": idx + 1,
            "hidden": {k: v["ok"] for k, v in r["hidden"].items()},
            "public": {k: v["ok"] for k, v in r["public"].items()},
            "mutation": {k: v["detected"] for k, v in r["mutation"].items()},
        }
        for idx, r in enumerate(rounds_data)
    ]
    return aggregated


def _median_outcome(
    outcomes: list[dict[str, Any]], error_rate_max: float, comparator: str
) -> dict[str, Any]:
    ok_flags = [
        bool(o["ok"] and compare_error_rate(o["error_rate"], error_rate_max, comparator))
        for o in outcomes
    ]
    error_rates = [o["error_rate"] for o in outcomes]
    last = outcomes[-1]
    return {
        "ok": _median_bool(ok_flags),
        "error_rate": _median(error_rates),
        "total": last["total"],
        "failed": last["failed"],
        "returncode": last["returncode"],
        "tail": last["tail"],
        "rounds_ok": ok_flags,
    }


def _median_bool(flags: list[bool]) -> bool:
    return sum(1 for f in flags if f) * 2 > len(flags)


def rubric_table(rubric: dict[str, Any]) -> list[dict[str, Any]]:
    """Flattened rubric rows used by ``run.py --rubric-only`` and tests."""
    rows: list[dict[str, Any]] = []
    for dim in rubric["dimensions"]:
        if dim["key"] == "test_quality":
            rows.append(
                {
                    "dimension": dim["key"],
                    "title": dim["title"],
                    "check": "per_missing_deduction",
                    "points": dim["max_points"],
                    "impl": "verifier.checks:check_test_quality",
                    "rules": f"-{dim['per_missing_deduction']}/missing of {len(dim['required_items'])}",
                }
            )
            continue
        if dim["key"] == "change_scope":
            rows.append(
                {
                    "dimension": dim["key"],
                    "title": dim["title"],
                    "check": "non_target_changed_lines",
                    "points": dim["max_points"],
                    "impl": "verifier.checks:check_change_scope",
                    "rules": dim["rules"],
                }
            )
            continue
        for check in dim["checks"]:
            rows.append(
                {
                    "dimension": dim["key"],
                    "title": dim["title"],
                    "check": check["id"],
                    "points": check["points"],
                    "impl": check.get("impl", ""),
                    "rules": "",
                }
            )
    return rows
