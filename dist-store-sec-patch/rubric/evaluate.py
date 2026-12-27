#!/usr/bin/env python3
"""Deterministic rubric evaluator for a candidate submission tree.

Usage:
    python rubric/evaluate.py --submission <root containing task/, env/, rubric/>
    python rubric/evaluate.py --submission . --no-tests

Outputs a JSON report with per-criterion yes/no, blocking criteria, and score.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

REFERENCE_ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = Path(__file__).resolve().parent / "protected_manifest.json"

CORE_MODULES = (
    "config.py",
    "db.py",
    "models.py",
    "authz.py",
    "patch_validator.py",
    "audit.py",
    "service.py",
    "main.py",
)
IMPLEMENTATION_MODULES = (
    "authz.py",
    "patch_validator.py",
    "audit.py",
    "service.py",
    "main.py",
)
IGNORED_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
IGNORED_SUFFIXES = (".pyc", ".pyo", ".db", ".db-wal", ".db-shm")
FORBIDDEN_IMPORTS = frozenset(
    {
        "requests",
        "urllib",
        "urllib3",
        "http",
        "socket",
        "ftplib",
        "telnetlib",
        "aiohttp",
        "subprocess",
    }
)
ALLOWED_THIRD_PARTY = frozenset(
    {"fastapi", "starlette", "pydantic", "sqlalchemy", "uvicorn"}
)
LOCAL_MODULES = frozenset(
    {
        "config",
        "db",
        "models",
        "authz",
        "patch_validator",
        "audit",
        "service",
        "main",
    }
)
DIMENSION_WEIGHTS = {"代码质量": 30, "测试质量": 30, "修改范围": 20, "代码规范": 20}
MAX_LINE_LENGTH = 100


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def _iter_python_files(app_dir: Path) -> list[Path]:
    files: list[Path] = []
    if not app_dir.exists():
        return files
    for path in sorted(app_dir.rglob("*.py")):
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        files.append(path)
    return files


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _top_level_functions(tree: ast.Module) -> set[str]:
    return {
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def _call_name(node: ast.Call) -> str | None:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return None


def _plain_call_name(node: ast.Call) -> str | None:
    return node.func.id if isinstance(node.func, ast.Name) else None


def _check_cq_01(app_dir: Path) -> bool:
    authz_path = app_dir / "authz.py"
    service_src = _read(app_dir / "service.py")
    if not authz_path.exists() or not service_src:
        return False
    try:
        tree = ast.parse(_read(authz_path))
    except SyntaxError:
        return False
    functions = _top_level_functions(tree)
    required_functions = {"authorize_patch_scope", "authorize_node_access"}
    if not required_functions.issubset(functions):
        return False
    authz_src = _read(authz_path)
    for code in ("unauthorized", "user_disabled", "missing_scope", "node_not_allowed"):
        if code not in authz_src:
            return False
    idx_scope = service_src.find("authorize_patch_scope(")
    idx_patch = service_src.find("PatchRecord(")
    return idx_scope != -1 and idx_patch != -1 and idx_scope < idx_patch


def _check_cq_02(app_dir: Path) -> bool:
    validator_path = app_dir / "patch_validator.py"
    service_src = _read(app_dir / "service.py")
    if not validator_path.exists() or not service_src:
        return False
    try:
        tree = ast.parse(_read(validator_path))
    except SyntaxError:
        return False
    functions = _top_level_functions(tree)
    if not {"validate_patch_payload", "decode_patch_body"}.issubset(functions):
        return False
    idx_patch = service_src.find("PatchRecord(")
    if idx_patch == -1:
        return False
    for marker in ("decode_patch_body(", "validate_patch_payload("):
        idx = service_src.find(marker)
        if idx == -1 or idx > idx_patch:
            return False
    validator_src = _read(validator_path)
    lower = validator_src.lower()
    if "body_too_large" not in validator_src:
        return False
    if "unknown_field" not in validator_src:
        return False
    if "max_body_bytes" not in validator_src or "max_notes_chars" not in validator_src:
        return False
    if "max_nodes_per_patch" not in validator_src:
        return False
    if "empty" not in lower:
        return False
    injection_markers = ["union", "drop table", "../", "control", "ord("]
    if sum(1 for marker in injection_markers if marker in lower) < 2:
        return False
    return True


def _check_cq_03(app_dir: Path) -> bool:
    audit_path = app_dir / "audit.py"
    models_path = app_dir / "models.py"
    service_src = _read(app_dir / "service.py")
    if not audit_path.exists() or not models_path.exists() or not service_src:
        return False
    try:
        audit_tree = ast.parse(_read(audit_path))
        service_tree = ast.parse(service_src)
    except SyntaxError:
        return False
    if "write_audit" not in _top_level_functions(audit_tree):
        return False
    audit_src = _read(audit_path)
    models_src = _read(models_path)
    for field_name in ("request_id", "user_id", "action", "result"):
        if field_name not in audit_src or field_name not in models_src:
            return False
    audit_calls = 0
    for node in ast.walk(service_tree):
        if isinstance(node, ast.Call):
            name = _call_name(node) or ""
            if "audit" in name.lower():
                audit_calls += 1
    if audit_calls < 4:
        return False
    for result_value in ("denied", "rejected", "success"):
        if result_value not in service_src:
            return False
    return True


def _check_cq_04(app_dir: Path) -> bool:
    for module in IMPLEMENTATION_MODULES + ("config.py", "db.py", "models.py"):
        path = app_dir / module
        if not path.exists():
            continue
        source = _read(path)
        lower = source.lower()
        if "tok-" in source or "password" in lower:
            return False
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return False
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and _plain_call_name(node) in {"eval", "exec", "compile"}:
                return False
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                if isinstance(node, ast.Import):
                    roots = [alias.name.split(".")[0] for alias in node.names]
                else:
                    roots = [(node.module or "").split(".")[0]]
                if any(root in FORBIDDEN_IMPORTS for root in roots):
                    return False
        if re.search(r"(?:SELECT|INSERT|UPDATE|DELETE)\b[^\"']*[\"']\s*\+", source):
            return False
        if re.search(r"(?:execute|exec_driver_sql)\s*\(\s*f[\"']", source):
            return False
    return True


def _run_tests(submission_root: Path, timeout: int = 180) -> dict:
    tests_dir = submission_root / "env" / "app" / "tests"
    if not tests_dir.exists():
        return {
            "ran": False,
            "returncode": None,
            "passed": 0,
            "failed": 0,
            "errors": 1,
            "output_tail": "missing env/app/tests",
        }
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "env/app/tests", "-q"],
            cwd=str(submission_root),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        return {
            "ran": False,
            "returncode": None,
            "passed": 0,
            "failed": 0,
            "errors": 1,
            "output_tail": f"pytest invocation failed: {exc}",
        }
    output = (proc.stdout or "") + "\n" + (proc.stderr or "")
    passed = int((re.search(r"(\d+) passed", output) or [0, 0])[1])
    failed = int((re.search(r"(\d+) failed", output) or [0, 0])[1])
    errors = int((re.search(r"(\d+) errors?", output) or [0, 0])[1])
    return {
        "ran": True,
        "returncode": proc.returncode,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "output_tail": output[-1200:],
    }


def _test_sources(app_dir: Path) -> tuple[str, str]:
    tests_dir = app_dir / "tests"
    if not tests_dir.exists():
        return "", ""
    sources: list[str] = []
    test_names: list[str] = []
    for path in sorted(tests_dir.rglob("*.py")):
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        text = _read(path)
        sources.append(text)
        for match in re.finditer(r"def\s+(test_\w+)\s*\(", text):
            test_names.append(match.group(1))
    return "\n".join(sources), " ".join(test_names)


def _check_tq_01(tests: dict) -> bool:
    return (
        tests.get("ran") is True
        and tests.get("returncode") == 0
        and tests.get("failed", 0) == 0
        and tests.get("errors", 0) == 0
        and tests.get("passed", 0) >= 10
    )


def _check_tq_02(tests_src: str) -> bool:
    if "status_code == 401" not in tests_src or "status_code == 403" not in tests_src:
        return False
    covered = sum(
        1
        for code in ("node_not_allowed", "user_disabled", "missing_scope")
        if code in tests_src
    )
    return covered >= 2


def _check_tq_03(test_names: str, tests_src: str) -> bool:
    combined = f"{test_names}\n{tests_src}".lower()
    boundary_ok = (
        ("min" in combined)
        and ("max" in combined)
        and ("empty" in combined)
        and ("overlong" in combined or "too_long" in combined or "too large" in combined)
    )
    injection_categories = 0
    if any(marker in combined for marker in ("union select", "drop table", "or 1=1", "sql")):
        injection_categories += 1
    if any(marker in combined for marker in ("$(id)", "$(", "&&", "`", "shell")):
        injection_categories += 1
    if any(marker in combined for marker in ("../", "..\\", "path_traversal", "path traversal")):
        injection_categories += 1
    if "injection" in combined:
        injection_categories += 1
    return boundary_ok and injection_categories >= 2


def _check_tq_04(tests_src: str) -> bool:
    for field_name in ("request_id", "user_id", "action", "result"):
        if field_name not in tests_src:
            return False
    no_write_check = "PatchRecord" in tests_src and (
        "== before" in tests_src
        or ("before" in tests_src and "after" in tests_src)
        or "no_write" in tests_src.lower()
        or "writes_nothing" in tests_src.lower()
    )
    return no_write_check


def _check_sc_01(app_dir: Path) -> bool:
    if not app_dir.exists():
        return False
    for module in IMPLEMENTATION_MODULES:
        if not (app_dir / module).exists():
            return False
    for path in sorted(app_dir.rglob("*")):
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        if path.is_symlink():
            return False
        if not path.is_file():
            continue
        rel = path.relative_to(app_dir).as_posix()
        if rel.endswith(IGNORED_SUFFIXES):
            continue
        if rel in CORE_MODULES:
            continue
        if rel.startswith("tests/") and rel.endswith(".py"):
            continue
        if rel.startswith("scripts/") and rel.endswith(".py"):
            continue
        return False
    return True


def _check_sc_02(submission_root: Path) -> bool:
    if not MANIFEST_PATH.exists():
        return False
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if not manifest:
        return False
    for rel_path, expected_hash in manifest.items():
        candidate = submission_root / rel_path
        if not candidate.exists() or _sha256(candidate) != expected_hash:
            return False
    return True


def _check_sc_03(app_dir: Path) -> bool:
    stdlib = set(getattr(sys, "stdlib_module_names", set()))
    allowed = stdlib | ALLOWED_THIRD_PARTY | LOCAL_MODULES
    for module in CORE_MODULES:
        path = app_dir / module
        if not path.exists():
            continue
        try:
            tree = ast.parse(_read(path))
        except SyntaxError:
            return False
        for node in ast.walk(tree):
            roots: list[str] = []
            if isinstance(node, ast.Import):
                roots = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0:
                    roots = [(node.module or "").split(".")[0]]
            for root in roots:
                if root not in allowed:
                    return False
                if root in FORBIDDEN_IMPORTS:
                    return False
    return True


def _check_st_01(app_dir: Path) -> bool:
    files = _iter_python_files(app_dir)
    if not files:
        return False
    for path in files:
        try:
            ast.parse(_read(path))
        except SyntaxError:
            return False
    return True


def _check_st_02(app_dir: Path) -> bool:
    files = _iter_python_files(app_dir)
    if not files:
        return False
    for path in files:
        text = _read(path)
        if not text.endswith("\n"):
            return False
        for line in text.splitlines():
            if "\t" in line:
                return False
            if line != line.rstrip():
                return False
            if len(line) > MAX_LINE_LENGTH:
                return False
    return True


def _check_st_03(app_dir: Path) -> bool:
    for module in CORE_MODULES:
        path = app_dir / module
        if not path.exists():
            continue
        try:
            tree = ast.parse(_read(path))
        except SyntaxError:
            return False
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name in {"__init__", "__new__"}:
                    continue
                if node.returns is None:
                    return False
            if isinstance(node, ast.ExceptHandler) and node.type is None:
                return False
            if isinstance(node, ast.Call) and _plain_call_name(node) == "print":
                return False
    return True


def evaluate_submission(
    submission_root: Path, *, run_tests: bool = True
) -> dict:
    submission_root = submission_root.resolve()
    app_dir = submission_root / "env" / "app"
    tests_result = (
        _run_tests(submission_root)
        if run_tests
        else {
            "ran": False,
            "returncode": None,
            "passed": 0,
            "failed": 0,
            "errors": 0,
            "output_tail": "tests skipped (--no-tests)",
        }
    )
    tests_src, test_names = _test_sources(app_dir)

    criteria: dict[str, bool] = {
        "CQ-01": _check_cq_01(app_dir),
        "CQ-02": _check_cq_02(app_dir),
        "CQ-03": _check_cq_03(app_dir),
        "CQ-04": _check_cq_04(app_dir),
        "TQ-01": _check_tq_01(tests_result) if run_tests else False,
        "TQ-02": _check_tq_02(tests_src),
        "TQ-03": _check_tq_03(test_names, tests_src),
        "TQ-04": _check_tq_04(tests_src),
        "SC-01": _check_sc_01(app_dir),
        "SC-02": _check_sc_02(submission_root),
        "SC-03": _check_sc_03(app_dir),
        "ST-01": _check_st_01(app_dir),
        "ST-02": _check_st_02(app_dir),
        "ST-03": _check_st_03(app_dir),
    }
    points = {
        "CQ-01": 10,
        "CQ-02": 8,
        "CQ-03": 7,
        "CQ-04": 5,
        "TQ-01": 10,
        "TQ-02": 8,
        "TQ-03": 7,
        "TQ-04": 5,
        "SC-01": 8,
        "SC-02": 6,
        "SC-03": 6,
        "ST-01": 7,
        "ST-02": 7,
        "ST-03": 6,
    }
    dimension_criteria = {
        "代码质量": ["CQ-01", "CQ-02", "CQ-03", "CQ-04"],
        "测试质量": ["TQ-01", "TQ-02", "TQ-03", "TQ-04"],
        "修改范围": ["SC-01", "SC-02", "SC-03"],
        "代码规范": ["ST-01", "ST-02", "ST-03"],
    }

    blocked_by: list[str] = []
    if not criteria["CQ-01"]:
        blocked_by.append("B1")
    if not criteria["CQ-02"]:
        blocked_by.append("B2")
    if not criteria["CQ-03"]:
        blocked_by.append("B3")
    if not criteria["SC-02"]:
        blocked_by.append("B4")
    if not criteria["CQ-04"] or not criteria["SC-03"]:
        blocked_by.append("B5")
    if run_tests and (
        tests_result.get("ran") is not True
        or tests_result.get("returncode") != 0
        or tests_result.get("failed", 0) > 0
        or tests_result.get("errors", 0) > 0
    ):
        blocked_by.append("B6")

    dimensions: dict[str, dict] = {}
    raw_total = 0
    for dim_name, ids in dimension_criteria.items():
        weight = DIMENSION_WEIGHTS[dim_name]
        passed_all = all(criteria[cid] for cid in ids)
        earned = weight if passed_all else 0
        raw_total += earned
        dimensions[dim_name] = {
            "weight": weight,
            "earned": earned,
            "passed": passed_all,
            "criteria": {cid: criteria[cid] for cid in ids},
        }

    blocked = bool(blocked_by)
    return {
        "submission": str(submission_root),
        "score": 0 if blocked else raw_total,
        "max_score": 100,
        "blocked": blocked,
        "blocked_by": blocked_by,
        "dimensions": dimensions,
        "criteria": criteria,
        "points": points,
        "tests": tests_result,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--submission",
        type=Path,
        default=REFERENCE_ROOT,
        help="candidate root containing env/, task/, rubric/",
    )
    parser.add_argument(
        "--no-tests",
        action="store_true",
        help="skip running pytest (static checks only)",
    )
    args = parser.parse_args()
    result = evaluate_submission(args.submission, run_tests=not args.no_tests)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if (not result["blocked"] and result["score"] >= 85) else 1


if __name__ == "__main__":
    raise SystemExit(main())
