#!/usr/bin/env python3
"""Executable rubric scorer for the JitCacheIR security-patching task.

Usage
-----
    python rubric.py --candidate <dir> --json
    python rubric.py --patch solution/patch.diff --json

A candidate directory has the same starter layout as the task workspace:
``code/jit_cacheir.py`` plus optional ``tests_candidate/``. The scorer:
  1. runs behavioural probes in a subprocess (direct + JIT bounds paths),
  2. runs the seven grading tests against the candidate,
  3. runs the candidate's own tests against both candidate and baseline,
  4. measures diff size / modified paths and static style checkpoints,
  5. returns per-checkpoint points, dimension points, and blocking status.

Weights, thresholds and file allowlists come from ``rubric_config.json``
(override with ``--config`` or ``RUBRIC_CONFIG``); nothing is hard-coded
in the scoring formulas.
"""

from __future__ import annotations

import argparse
import ast
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

TASK_ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = TASK_ROOT / "rubric_config.json"
DIMENSIONS = ("code_quality", "test_quality", "change_scope", "code_style")
DEBUG_PATTERN = re.compile(r"\b(?:print|breakpoint)\s*\(|#\s*type:\s*ignore|TODO")


def load_config(path: Path | None = None) -> dict[str, Any]:
    """Load and validate the rubric configuration."""
    resolved = path or Path(os.environ.get("RUBRIC_CONFIG", DEFAULT_CONFIG))
    config = json.loads(resolved.read_text(encoding="utf-8"))
    weights = config.get("weights", {})
    if set(weights) != set(DIMENSIONS):
        raise ValueError(f"weights must define exactly {DIMENSIONS}, got {sorted(weights)}")
    if sum(int(v) for v in weights.values()) != int(config.get("scale", 100)):
        raise ValueError("dimension weights must sum to scale")
    return config


def _run(cmd: list[str], cwd: Path, env: dict[str, str] | None = None, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        env=merged,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _pytest_summary(output: str) -> dict[str, int]:
    counts = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0}
    for key, pat in (
        ("passed", r"(\d+) passed"),
        ("failed", r"(\d+) failed"),
        ("errors", r"(\d+) error"),
        ("skipped", r"(\d+) skipped"),
    ):
        match = re.search(pat, output)
        if match:
            counts[key] = int(match.group(1))
    return counts


PROBE_SCRIPT = r"""
import json
from code.jit_cacheir import (
    GUARD_MAGIC, JitCache, JitSecurityError, compile_block, emit_store,
)

result = {"error_code_expected": "E_OUT_OF_BOUNDS"}
c = JitCache(64)
try:
    emit_store(c, 60, 8, 0xDEADBEEF)
    result["direct_rejected"] = False
except JitSecurityError as exc:
    result["direct_rejected"] = getattr(exc, "code", None) == "E_OUT_OF_BOUNDS"
except Exception:
    result["direct_rejected"] = False
result["direct_header_ok"] = c.header_bytes() == GUARD_MAGIC
result["direct_buffer_clean"] = c.buffer_bytes() == b"\x00" * 64

c2 = JitCache(64)
try:
    compile_block(c2, [("store", 60, 8, 0xDEADBEEF)])
    result["jit_rejected"] = False
except JitSecurityError as exc:
    result["jit_rejected"] = getattr(exc, "code", None) == "E_OUT_OF_BOUNDS"
except Exception:
    result["jit_rejected"] = False
result["jit_header_ok"] = c2.header_bytes() == GUARD_MAGIC
result["jit_buffer_clean"] = c2.buffer_bytes() == b"\x00" * 64
print(json.dumps(result))
"""


def _probe_candidate(candidate_code: Path) -> dict[str, Any]:
    """Import the candidate in an isolated temp dir and probe both store paths."""
    with tempfile.TemporaryDirectory(prefix="jit_probe_") as tmp:
        root = Path(tmp)
        (root / "code").mkdir()
        shutil.copy2(candidate_code, root / "code" / "jit_cacheir.py")
        init = candidate_code.parent / "__init__.py"
        if init.exists():
            shutil.copy2(init, root / "code" / "__init__.py")
        else:
            (root / "code" / "__init__.py").write_text("", encoding="utf-8")
        proc = _run([sys.executable, "-c", PROBE_SCRIPT], cwd=root, env={"PYTHONPATH": str(root)})
        if proc.returncode != 0:
            return {
                "direct_rejected": False,
                "direct_header_ok": False,
                "direct_buffer_clean": False,
                "jit_rejected": False,
                "jit_header_ok": False,
                "jit_buffer_clean": False,
                "probe_error": proc.stderr.strip()[-400:],
            }
        try:
            return json.loads(proc.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return {"probe_error": f"unparseable probe output: {proc.stdout!r}"}


def _candidate_files(candidate_dir: Path) -> set[str]:
    ignored_parts = {"__pycache__", ".pytest_cache", ".git"}
    files: set[str] = set()
    for path in candidate_dir.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(candidate_dir)
        if any(part in ignored_parts for part in rel.parts):
            continue
        files.add(rel.as_posix())
    return files


def _prepare_grading_dir(candidate_dir: Path, task_root: Path, tmp: Path) -> None:
    code_src = candidate_dir / "code"
    (tmp / "code").mkdir(parents=True, exist_ok=True)
    for name in ("__init__.py", "jit_cacheir.py"):
        src = code_src / name
        if src.exists():
            shutil.copy2(src, tmp / "code" / name)
    shutil.copytree(task_root / "tests", tmp / "tests")
    shutil.copy2(task_root / "pytest.ini", tmp / "pytest.ini")


def _run_grader_tests(candidate_dir: Path, task_root: Path) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="jit_grade_") as tmp:
        root = Path(tmp)
        _prepare_grading_dir(candidate_dir, task_root, root)
        proc = _run(
            [sys.executable, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"],
            cwd=root,
            timeout=90,
        )
        counts = _pytest_summary(proc.stdout + "\n" + proc.stderr)
        return {
            "returncode": proc.returncode,
            "counts": counts,
            "output_tail": (proc.stdout + proc.stderr).strip().splitlines()[-1:],
        }


def _run_candidate_tests(candidate_dir: Path, task_root: Path, candidate_code: Path) -> dict[str, Any]:
    tests_dir = candidate_dir / "tests_candidate"
    if not tests_dir.is_dir():
        return {"present": False, "passed_on_candidate": False, "failed_on_baseline": False}

    test_funcs = 0
    for py in tests_dir.rglob("test_*.py"):
        try:
            tree = ast.parse(py.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        test_funcs += sum(
            1 for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
        )
    if test_funcs == 0:
        return {"present": False, "test_functions": 0, "passed_on_candidate": False, "failed_on_baseline": False}

    def run_with(code_src: Path, label: str) -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix=f"jit_tq_{label}_") as tmp:
            root = Path(tmp)
            (root / "code").mkdir()
            shutil.copy2(code_src, root / "code" / "jit_cacheir.py")
            init = summary_init(code_src)
            (root / "code" / "__init__.py").write_text(init, encoding="utf-8")
            shutil.copytree(tests_dir, root / "tests_candidate")
            proc = _run(
                [sys.executable, "-m", "pytest", "tests_candidate", "-q", "-p", "no:cacheprovider"],
                cwd=root,
                env={"PYTHONPATH": str(root)},
                timeout=90,
            )
            counts = _pytest_summary(proc.stdout + "\n" + proc.stderr)
            return {"returncode": proc.returncode, "counts": counts}

    cand = run_with(candidate_code, "candidate")
    baseline = run_with(task_root / "code" / "jit_cacheir.py", "baseline")
    passed_on_candidate = cand["returncode"] == 0 and cand["counts"]["passed"] > 0
    failed_on_baseline = baseline["returncode"] != 0 and (
        baseline["counts"]["failed"] > 0 or baseline["counts"]["errors"] > 0
    )
    return {
        "present": True,
        "test_functions": test_funcs,
        "passed_on_candidate": passed_on_candidate,
        "candidate_counts": cand["counts"],
        "failed_on_baseline": failed_on_baseline,
        "baseline_counts": baseline["counts"],
    }


def summary_init(code_src: Path) -> str:
    init = code_src.parent / "__init__.py"
    if init.exists():
        return init.read_text(encoding="utf-8")
    return ""


def score_code_quality(probe: dict[str, Any], source: str, config: dict[str, Any]) -> dict[str, Any]:
    """Code-quality checkpoints (fractions of the dimension weight)."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        tree = None
    guard_source = ""
    calls_guard: dict[str, bool] = {}
    if tree is not None:
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                segment = ast.get_source_segment(source, node) or ""
                if node.name == "patch_guard":
                    guard_source = segment
                if node.name in ("emit_store", "compile_block"):
                    calls_guard[node.name] = any(
                        isinstance(sub, ast.Call)
                        and isinstance(sub.func, ast.Name)
                        and sub.func.id == "patch_guard"
                        for sub in ast.walk(node)
                    )
    expected_code = str(config["grading"]["expected_error_code"])
    checks = {
        "CQ1_direct_bounds": (10, bool(probe.get("direct_rejected") and probe.get("direct_header_ok") and probe.get("direct_buffer_clean"))),
        "CQ2_jit_bounds": (10, bool(probe.get("jit_rejected") and probe.get("jit_header_ok") and probe.get("jit_buffer_clean"))),
        "CQ3_guard_checks_end_and_code": (
            5,
            bool(re.search(r"offset\s*\+\s*size", guard_source)
                 and (expected_code in guard_source or "ERR_OUT_OF_BOUNDS" in guard_source)),
        ),
        "CQ4_shared_guard_called": (
            5,
            bool(calls_guard.get("emit_store") and calls_guard.get("compile_block")),
        ),
    }
    max_points = sum(weight for weight, _ in checks.values())
    earned = sum(weight for weight, ok in checks.values() if ok)
    return {
        "earned": earned,
        "max": max_points,
        "fraction": earned / max_points if max_points else 0.0,
        "checkpoints": {name: {"weight": weight, "passed": ok} for name, (weight, ok) in checks.items()},
    }


def score_test_quality(test_result: dict[str, Any]) -> dict[str, Any]:
    """Test-quality checkpoints: candidate tests exist, pass on fix, fail on baseline."""
    checks = {
        "TQ1_candidate_tests_present": (5, bool(test_result.get("present"))),
        "TQ2_tests_pass_on_candidate": (10, bool(test_result.get("passed_on_candidate"))),
        "TQ3_tests_fail_on_baseline": (10, bool(test_result.get("failed_on_baseline"))),
    }
    max_points = sum(weight for weight, _ in checks.values())
    earned = sum(weight for weight, ok in checks.values() if ok)
    return {
        "earned": earned,
        "max": max_points,
        "fraction": earned / max_points if max_points else 0.0,
        "checkpoints": {name: {"weight": weight, "passed": ok} for name, (weight, ok) in checks.items()},
        "detail": test_result,
    }


def score_change_scope(candidate_dir: Path, baseline_code: Path, config: dict[str, Any]) -> dict[str, Any]:
    """Change-scope checkpoints: diff size budget and allowed paths only."""
    candidate_code = candidate_dir / "code" / "jit_cacheir.py"
    baseline_lines = baseline_code.read_text(encoding="utf-8").splitlines(keepends=True)
    candidate_lines = candidate_code.read_text(encoding="utf-8").splitlines(keepends=True)
    changed = 0
    for line in difflib.unified_diff(baseline_lines, candidate_lines, n=0):
        if line.startswith(("+++", "---", "@@")):
            continue
        if line.startswith(("+", "-")):
            changed += 1
    scope_cfg = config["change_scope"]
    allowed_files = set(scope_cfg["allowed_files"])
    allowed_prefixes = tuple(scope_cfg["allowed_prefixes"])
    files = _candidate_files(candidate_dir)
    disallowed = sorted(
        rel for rel in files
        if rel not in allowed_files and not rel.startswith(allowed_prefixes)
    )
    init_matches = True
    candidate_init = candidate_dir / "code" / "__init__.py"
    baseline_init = baseline_code.parent / "__init__.py"
    if candidate_init.exists() and baseline_init.exists():
        init_matches = candidate_init.read_bytes() == baseline_init.read_bytes()
    budget = int(scope_cfg["max_changed_lines"])
    checks = {
        "CS1_minimal_diff": (15, changed <= budget),
        "CS2_allowed_paths_only": (10, not disallowed and init_matches),
    }
    max_points = sum(weight for weight, _ in checks.values())
    earned = sum(weight for weight, ok in checks.values() if ok)
    return {
        "earned": earned,
        "max": max_points,
        "fraction": earned / max_points if max_points else 0.0,
        "changed_lines": changed,
        "allowed_max_lines": budget,
        "disallowed_files": disallowed,
        "checkpoints": {name: {"weight": weight, "passed": ok} for name, (weight, ok) in checks.items()},
    }


def score_code_style(source: str, config: dict[str, Any]) -> dict[str, Any]:
    """Code-style checkpoints: syntax, annotations/docstrings, no debug markers, line length."""
    style_cfg = config["code_style"]
    compiled_ok = True
    tree = None
    try:
        compile(source, "<candidate>", "exec")
        tree = ast.parse(source)
    except SyntaxError:
        compiled_ok = False
    public_ok = False
    if tree is not None:
        required = set(style_cfg["required_public_functions"])
        found: dict[str, ast.FunctionDef] = {
            node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)
        }
        public_ok = bool(required) and all(
            name in found
            and found[name].returns is not None
            and ast.get_docstring(found[name]) is not None
            for name in required
        )
    max_len = max((len(line) for line in source.splitlines()), default=0)
    checks = {
        "ST1_compiles": (5, compiled_ok),
        "ST2_public_api_typed_documented": (5, public_ok),
        "ST3_no_debug_markers": (5, not DEBUG_PATTERN.search(source)),
        "ST4_line_length": (5, max_len <= int(style_cfg["max_line_length"])),
    }
    max_points = sum(weight for weight, _ in checks.values())
    earned = sum(weight for weight, ok in checks.values() if ok)
    return {
        "earned": earned,
        "max": max_points,
        "fraction": earned / max_points if max_points else 0.0,
        "max_line_length": max_len,
        "checkpoints": {name: {"weight": weight, "passed": ok} for name, (weight, ok) in checks.items()},
    }


def score_candidate(
    candidate_dir: Path,
    task_root: Path = TASK_ROOT,
    config_path: Path | None = None,
) -> dict[str, Any]:
    """Score one candidate workspace and return a JSON-serialisable report."""
    config = load_config(config_path)
    candidate_dir = candidate_dir.resolve()
    task_root = task_root.resolve()
    candidate_code = candidate_dir / "code" / "jit_cacheir.py"
    if not candidate_code.exists():
        return {
            "candidate": str(candidate_dir),
            "blocked": True,
            "blocking_failures": ["B0_candidate_code_missing"],
            "raw_total": 0.0,
            "final_score": 0.0,
        }

    source = candidate_code.read_text(encoding="utf-8")
    baseline_code = task_root / "code" / "jit_cacheir.py"
    probe = _probe_candidate(candidate_code)
    grader = _run_grader_tests(candidate_dir, task_root)
    test_result = _run_candidate_tests(candidate_dir, task_root, candidate_code)

    dimension_results = {
        "code_quality": score_code_quality(probe, source, config),
        "test_quality": score_test_quality(test_result),
        "change_scope": score_change_scope(candidate_dir, baseline_code, config),
        "code_style": score_code_style(source, config),
    }

    weights = {name: int(config["weights"][name]) for name in DIMENSIONS}
    points: dict[str, float] = {}
    for name in DIMENSIONS:
        fraction = float(dimension_results[name]["fraction"])
        dim_points = round(weights[name] * fraction, 2)
        dimension_results[name]["max_points"] = weights[name]
        dimension_results[name]["points"] = dim_points
        points[name] = dim_points
    raw_total = round(sum(points.values()), 2)

    expected_tests = int(config["grading"]["expected_grader_tests"])
    grader_counts = grader["counts"]
    grader_ok = (
        grader["returncode"] == 0
        and grader_counts["passed"] == expected_tests
        and grader_counts["failed"] == 0
        and grader_counts["errors"] == 0
    )
    header_ok = bool(
        probe.get("direct_header_ok")
        and probe.get("direct_buffer_clean")
        and probe.get("jit_header_ok")
        and probe.get("jit_buffer_clean")
    )
    blocking_failures: list[str] = []
    if not grader_ok:
        blocking_failures.append(
            f"B1_grader_tests_failed(rc={grader['returncode']},counts={grader_counts})"
        )
    if not header_ok:
        blocking_failures.append("B2_oob_corrupted_buffer_or_header")
    for name in config["code_style"]["required_public_functions"]:
        if not re.search(rf"^def {re.escape(name)}\s*\(", source, flags=re.MULTILINE):
            blocking_failures.append(f"B3_public_api_missing:{name}")
    candidate_tests = candidate_dir / "tests"
    if candidate_tests.exists():
        baseline_tests = task_root / "tests"

        def snapshot(root: Path) -> dict[str, bytes]:
            ignored = {"__pycache__", ".pytest_cache"}
            files: dict[str, bytes] = {}
            for path in root.rglob("*"):
                if not path.is_file():
                    continue
                rel = path.relative_to(root)
                if any(part in ignored for part in rel.parts):
                    continue
                files[rel.as_posix()] = path.read_bytes()
            return files

        if snapshot(candidate_tests) != snapshot(baseline_tests):
            blocking_failures.append("B4_grading_tests_modified")

    blocked = bool(blocking_failures)
    try:
        display_candidate = candidate_dir.relative_to(task_root).as_posix()
    except ValueError:
        display_candidate = str(candidate_dir)
    return {
        "candidate": display_candidate,
        "config_version": config.get("version"),
        "weights": weights,
        "dimensions": dimension_results,
        "raw_total": raw_total,
        "blocked": blocked,
        "blocking_failures": blocking_failures,
        "final_score": 0.0 if blocked else raw_total,
        "probe": probe,
        "grader": grader,
        "candidate_tests": test_result,
    }


def _strip_diff_path(raw: str) -> str:
    """Normalise a ``---``/``+++`` header path (drop timestamps and a/ b/ prefixes)."""
    path = raw.split("\t", 1)[0].strip()
    if path in ("", "/dev/null"):
        return path
    if path.startswith(("a/", "b/")):
        return path[2:]
    return path


def apply_unified_diff(patch_text: str, root: Path) -> None:
    """Apply a unified diff under ``root`` using only the Python standard library.

    The task must be reproducible in the declared ``python:3.11-slim`` image,
    which does not ship the ``patch(1)`` binary, so rubric scoring cannot rely
    on an external patch tool. Supports multi-file diffs, new files
    (``--- /dev/null``), file deletion and standard ``\\ No newline`` markers.
    """
    lines = patch_text.splitlines(keepends=True)
    index = 0
    while index < len(lines):
        if not lines[index].startswith("--- "):
            index += 1
            continue
        old_path = _strip_diff_path(lines[index][4:])
        index += 1
        if index >= len(lines) or not lines[index].startswith("+++ "):
            raise ValueError("malformed unified diff: missing +++ header")
        new_path = _strip_diff_path(lines[index][4:])
        index += 1
        target_path = root / (new_path if new_path not in ("", "/dev/null") else old_path)
        if old_path == "/dev/null":
            original: list[str] = []
        else:
            original = target_path.read_text(encoding="utf-8").splitlines(keepends=True)

        result: list[str] = []
        cursor = 0
        while index < len(lines) and lines[index].startswith("@@"):
            match = re.match(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", lines[index])
            if not match:
                raise ValueError(f"malformed hunk header: {lines[index]!r}")
            old_start = int(match.group(1))
            old_count = int(match.group(2)) if match.group(2) is not None else 1
            new_count = int(match.group(4)) if match.group(4) is not None else 1
            start = old_start - 1 if old_count else old_start
            if start < cursor or start > len(original):
                raise ValueError(f"hunk out of range at old line {old_start}")
            result.extend(original[cursor:start])
            cursor = start
            index += 1
            old_seen = 0
            new_seen = 0
            while index < len(lines) and not lines[index].startswith(("@@", "--- ")):
                body = lines[index]
                if body.startswith("\\"):
                    if result and result[-1].endswith("\n"):
                        result[-1] = result[-1][:-1]
                    index += 1
                    continue
                if body in ("\n", "\r\n", ""):
                    tag, content = " ", body
                else:
                    tag, content = body[0], body[1:]
                if tag == " ":
                    if cursor >= len(original) or original[cursor] != content:
                        raise ValueError(f"context mismatch at old line {cursor + 1}: {content!r}")
                    result.append(content)
                    cursor += 1
                    old_seen += 1
                    new_seen += 1
                elif tag == "-":
                    if cursor >= len(original) or original[cursor] != content:
                        raise ValueError(f"deletion mismatch at old line {cursor + 1}: {content!r}")
                    cursor += 1
                    old_seen += 1
                elif tag == "+":
                    result.append(content)
                    new_seen += 1
                else:
                    break
                index += 1
            if old_seen != old_count or new_seen != new_count:
                raise ValueError(
                    "hunk line count mismatch "
                    f"(old {old_seen}/{old_count}, new {new_seen}/{new_count})"
                )
        result.extend(original[cursor:])
        if new_path == "/dev/null":
            target_path.unlink(missing_ok=True)
        else:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_text("".join(result), encoding="utf-8")


def materialize_patch(patch_path: Path, task_root: Path = TASK_ROOT) -> Path:
    """Copy the starter code and apply a unified diff into a new temp candidate dir."""
    tmp = Path(tempfile.mkdtemp(prefix="jit_candidate_"))
    shutil.copytree(
        task_root / "code",
        tmp / "code",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    apply_unified_diff(patch_path.read_text(encoding="utf-8"), tmp)
    return tmp


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score a JitCacheIR candidate with the executable rubric")
    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument("--candidate", type=Path, help="candidate workspace directory")
    source_group.add_argument("--patch", type=Path, help="unified diff to apply to the starter code")
    parser.add_argument("--task-root", type=Path, default=TASK_ROOT)
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--json", action="store_true", help="emit the full JSON report")
    parser.add_argument("--min-score", type=float, default=None, help="exit 1 when final_score is below this")
    args = parser.parse_args(argv)

    temp_candidate: Path | None = None
    try:
        if args.patch is not None:
            temp_candidate = materialize_patch(args.patch.resolve(), args.task_root.resolve())
            candidate_dir = temp_candidate
        else:
            candidate_dir = args.candidate
        report = score_candidate(candidate_dir, args.task_root, args.config)
        if args.patch is not None:
            try:
                patch_label = args.patch.resolve().relative_to(args.task_root.resolve()).as_posix()
            except ValueError:
                patch_label = str(args.patch)
            report["candidate"] = f"patch:{patch_label}"
    finally:
        if temp_candidate is not None:
            shutil.rmtree(temp_candidate, ignore_errors=True)

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(f"candidate: {report.get('candidate')}")
        print(f"raw_total: {report.get('raw_total')}  blocked: {report.get('blocked')}  final_score: {report.get('final_score')}")
        for name in DIMENSIONS:
            dim = report.get("dimensions", {}).get(name, {})
            print(f"  {name}: {dim.get('points', 0)}/{dim.get('max_points', 0)}")
            for checkpoint, detail in dim.get("checkpoints", {}).items():
                print(f"    {'PASS' if detail['passed'] else 'FAIL'} {checkpoint}")
        if report.get("blocking_failures"):
            print("blocking_failures:")
            for failure in report["blocking_failures"]:
                print(f"  - {failure}")
    if args.min_score is not None and float(report.get("final_score", 0.0)) < args.min_score:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
