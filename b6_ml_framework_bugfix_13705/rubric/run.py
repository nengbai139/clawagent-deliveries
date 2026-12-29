#!/usr/bin/env python3
"""TensorGraph Bug Fixing 任务（#13705）的自动判分器。

对候选解目录（默认 `reference_solution/src`）执行：
  1. 必需文件存在性检查；
  2. 与 `environment/src` 的 diff 统计（修改范围）；
  3. pytest 功能测试 + 行覆盖率（coverage JSON）；
  4. ruff 静态检查；
  5. AST / 文本规范检查；
并按 `rubric.yaml` 的 4 维 20 条细则打分，按 `blocking_criteria.yaml` 归零。
输出为确定性 JSON（不写时间戳）。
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
import xml.etree.ElementTree as ET
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
ENV_SRC = PACKAGE_ROOT / "environment" / "src"
DEFAULT_CANDIDATE = PACKAGE_ROOT / "reference_solution" / "src"
TEST_DIR = PACKAGE_ROOT / "test"

ALLOWED_MODIFIED = {"autograd.py", "optimizer.py"}
REQUIRED_FILES = ("autograd.py", "optimizer.py")
MAX_DIFF_TOTAL = 80
MAX_DIFF_PER_FILE = 40
MIN_COVERAGE = 85.0
CHANGED_LINE_COVERAGE_MIN = 0.90
MAX_LINE_LENGTH = 100
RUFF_SELECT = "E,F,W,I"
REQUIRED_API = ("matmul_backward", "relu_backward", "backward", "lr_schedule", "SGD")

ITEM_TESTS = {
    "CQ-02": (
        "test_matmul_backward_gradients_match_numeric",
        "test_matmul_backward_shapes_match_inputs",
    ),
    "CQ-03": (
        "test_relu_backward_chain_rule",
        "test_relu_backward_zero_boundary_is_zero",
    ),
    "CQ-04": (
        "test_lr_schedule_clamps_after_total_steps",
        "test_lr_schedule_rejects_invalid_arguments",
    ),
    "CQ-05": (
        "test_sgd_first_step_uses_schedule_lr_for_step_1",
        "test_sgd_second_step_uses_step_2_lr",
    ),
    "TQ-03": ("test_mlp_backward_matches_numeric_finite_difference",),
    "TQ-04": ("test_sgd_training_loop_reduces_loss",),
}

DIMENSIONS = {
    "code_quality": "代码质量",
    "test_quality": "测试质量",
    "change_scope": "修改范围",
    "code_style": "代码规范",
}


def _ignore(name: str) -> bool:
    return name in {"__pycache__", ".pytest_cache"} or name.endswith(".pyc")


def _inventory(directory: Path) -> list[str]:
    if not directory.is_dir():
        return []
    return sorted(
        str(path.relative_to(directory))
        for path in directory.rglob("*")
        if path.is_file() and not any(_ignore(part) for part in path.parts)
    )


def _diff_lines(old_text: str, new_text: str):
    old_lines = old_text.splitlines()
    new_lines = new_text.splitlines()
    added = 0
    removed = 0
    changed_new: list[tuple[int, str]] = []
    matcher = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        removed += i2 - i1
        added += j2 - j1
        for index in range(j1, j2):
            changed_new.append((index + 1, new_lines[index]))
    return added, removed, changed_new


def _diff_stats(candidate: Path) -> dict:
    env_files = set(_inventory(ENV_SRC))
    cand_files = set(_inventory(candidate))
    changed = []
    added_files = sorted(cand_files - env_files)
    removed_files = sorted(env_files - cand_files)
    per_file: dict[str, dict] = {}
    total_added = 0
    total_removed = 0
    changed_lines: dict[str, list[tuple[int, str]]] = {}

    for name in sorted(env_files & cand_files):
        old_text = (ENV_SRC / name).read_text(encoding="utf-8")
        new_text = (candidate / name).read_text(encoding="utf-8")
        if old_text == new_text:
            continue
        added, removed, lines = _diff_lines(old_text, new_text)
        changed.append(name)
        per_file[name] = {"added": added, "removed": removed}
        changed_lines[name] = lines
        total_added += added
        total_removed += removed

    for name in added_files:
        text = (candidate / name).read_text(encoding="utf-8")
        lines = text.splitlines()
        per_file[name] = {"added": len(lines), "removed": 0}
        total_added += len(lines)
        changed_lines[name] = [(i + 1, line) for i, line in enumerate(lines)]

    for name in removed_files:
        text = (ENV_SRC / name).read_text(encoding="utf-8")
        per_file[name] = {"added": 0, "removed": len(text.splitlines())}
        total_removed += len(text.splitlines())

    return {
        "changed_files": changed,
        "added_files": added_files,
        "removed_files": removed_files,
        "per_file": per_file,
        "total_added": total_added,
        "total_removed": total_removed,
        "total_diff_lines": total_added + total_removed,
        "changed_lines": changed_lines,
    }


def _materialize(candidate: Path, workdir: Path) -> Path:
    overlay = workdir / "src"
    overlay.mkdir(parents=True, exist_ok=True)
    for item in sorted(ENV_SRC.glob("*.py")):
        shutil.copy2(item, overlay / item.name)
    for item in sorted(candidate.glob("*.py")):
        shutil.copy2(item, overlay / item.name)
    return overlay


def _run_tests(src_dir: Path, workdir: Path) -> dict:
    junit = workdir / "junit.xml"
    cov_json = workdir / "coverage.json"
    env = os.environ.copy()
    env["TENSORGRAPH_SRC_DIR"] = str(src_dir)
    env["COVERAGE_FILE"] = str(workdir / ".coverage")
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        str(TEST_DIR / "test_autograd.py"),
        str(TEST_DIR / "test_optimizer.py"),
        "-q",
        "--no-header",
        "-p",
        "no:cacheprovider",
        f"--junitxml={junit}",
        f"--cov={src_dir}",
        f"--cov-report=json:{cov_json}",
    ]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(PACKAGE_ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
        )
        returncode = proc.returncode
        output_tail = (proc.stdout + proc.stderr)[-2000:]
    except subprocess.TimeoutExpired:
        returncode = -1
        output_tail = "pytest timed out after 300s"

    tests = failures = errors = skipped = 0
    passed_base: set[str] = set()
    if junit.is_file():
        root = ET.parse(junit).getroot()
        suite = root.find("testsuite") if root.tag == "testsuites" else root
        if suite is not None:
            tests = int(suite.get("tests", 0))
            failures = int(suite.get("failures", 0))
            errors = int(suite.get("errors", 0))
            skipped = int(suite.get("skipped", 0))
            for case in suite.iter("testcase"):
                failed = any(
                    case.find(tag) is not None
                    for tag in ("failure", "error", "skipped")
                )
                if not failed:
                    name = case.get("name", "")
                    passed_base.add(name.split("[", 1)[0])

    percent = 0.0
    file_coverage: dict[str, dict] = {}
    if cov_json.is_file():
        report = json.loads(cov_json.read_text(encoding="utf-8"))
        percent = float(report.get("totals", {}).get("percent_covered", 0.0))
        for file_key, info in report.get("files", {}).items():
            name = Path(file_key).name
            summary = info.get("summary", {})
            executed = set(info.get("executed_lines", []))
            missing = set(info.get("missing_lines", []))
            file_coverage[name] = {
                "percent": float(summary.get("percent_covered", 0.0)),
                "executed_lines": executed,
                "tracked_lines": executed | missing,
            }

    return {
        "returncode": returncode,
        "tests": tests,
        "failures": failures,
        "errors": errors,
        "skipped": skipped,
        "passed_tests": passed_base,
        "percent_covered": percent,
        "file_coverage": file_coverage,
        "output_tail": output_tail,
    }


def _find_ruff() -> str | None:
    env_bin = os.environ.get("RUFF_BIN")
    if env_bin and Path(env_bin).is_file():
        return env_bin
    sibling = Path(sys.executable).parent / "ruff"
    if sibling.is_file():
        return str(sibling)
    return shutil.which("ruff")


def _run_ruff(directory: Path) -> dict:
    ruff = _find_ruff()
    if ruff is None:
        return {"available": False, "violations": -1, "messages": ["ruff not installed"]}
    cmd = [
        ruff,
        "check",
        "--isolated",
        "--no-cache",
        "--select",
        RUFF_SELECT,
        "--line-length",
        str(MAX_LINE_LENGTH),
        "--output-format",
        "json",
        str(directory),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    try:
        payload = json.loads(proc.stdout or "[]")
    except json.JSONDecodeError:
        return {
            "available": True,
            "violations": -1,
            "messages": [f"ruff output unparsable: {proc.stderr[-500:]}"],
        }
    messages = []
    for entry in payload:
        code = entry.get("code") or entry.get("rule") or "?"
        filename = Path(entry.get("filename", "")).name
        location = entry.get("location", {})
        messages.append(
            f"{code} {filename}:{location.get('row', '?')}:{location.get('column', '?')}"
        )
    return {"available": True, "violations": len(payload), "messages": messages}


def _ast_checks(candidate: Path) -> dict:
    py_files = sorted(candidate.glob("*.py"))
    parse_ok = True
    print_calls: list[str] = []
    noqa_hits: list[str] = []
    missing_docstrings: list[str] = []
    long_lines: list[str] = []
    api_found: set[str] = set()
    sgd_step_found = False

    for path in py_files:
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), 1):
            if len(line) > MAX_LINE_LENGTH:
                long_lines.append(f"{path.name}:{lineno} ({len(line)} > {MAX_LINE_LENGTH})")
            if re.search(r"#\s*(noqa|type:\s*ignore)", line):
                noqa_hits.append(f"{path.name}:{lineno}")
        try:
            tree = ast.parse(text, filename=str(path))
        except SyntaxError as exc:
            parse_ok = False
            missing_docstrings.append(f"{path.name}: syntax error {exc}")
            continue

        if not ast.get_docstring(tree):
            missing_docstrings.append(f"{path.name}: module")

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Name) and func.id == "print":
                    print_calls.append(f"{path.name}:{node.lineno}")
                elif isinstance(func, ast.Attribute) and func.attr == "print":
                    print_calls.append(f"{path.name}:{node.lineno}")

        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                if not node.name.startswith("_"):
                    api_found.add(node.name)
                    if not ast.get_docstring(node):
                        missing_docstrings.append(f"{path.name}:{node.name}")
            elif isinstance(node, ast.ClassDef):
                if not node.name.startswith("_"):
                    api_found.add(node.name)
                    if not ast.get_docstring(node):
                        missing_docstrings.append(f"{path.name}:{node.name}")
                for member in node.body:
                    if isinstance(member, ast.FunctionDef):
                        if member.name == "step" and node.name == "SGD":
                            sgd_step_found = True
                        if not member.name.startswith("_") and not ast.get_docstring(member):
                            missing_docstrings.append(
                                f"{path.name}:{node.name}.{member.name}"
                            )

    return {
        "parse_ok": parse_ok,
        "print_calls": print_calls,
        "noqa_hits": noqa_hits,
        "missing_docstrings": missing_docstrings,
        "long_lines": long_lines,
        "api_found": sorted(api_found),
        "api_complete": all(name in api_found for name in REQUIRED_API) and sgd_step_found,
    }


def _changed_line_coverage(diff_stats: dict, tests: dict) -> dict:
    total = 0
    covered = 0
    uncovered: list[str] = []
    for name, lines in diff_stats["changed_lines"].items():
        info = tests["file_coverage"].get(name, {})
        executed = info.get("executed_lines", set())
        tracked = info.get("tracked_lines", set())
        for lineno, text in lines:
            stripped = text.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if lineno not in tracked:
                continue  # 注释/文档字符串/续行等非 coverage statement 行不计入
            total += 1
            if lineno in executed:
                covered += 1
            else:
                uncovered.append(f"{name}:{lineno}")
    ratio = (covered / total) if total else 0.0
    return {"total": total, "covered": covered, "ratio": ratio, "uncovered": uncovered}


def grade(candidate: Path) -> dict:
    if not candidate.is_dir():
        raise FileNotFoundError(f"candidate directory not found: {candidate}")

    missing_required = [f for f in REQUIRED_FILES if not (candidate / f).is_file()]
    diff_stats = _diff_stats(candidate)

    with tempfile.TemporaryDirectory(prefix="tensorgraph_grade_") as tmp_name:
        workdir = Path(tmp_name)
        if missing_required:
            tests = {
                "returncode": -1,
                "tests": 0,
                "failures": 0,
                "errors": 0,
                "skipped": 0,
                "passed_tests": set(),
                "percent_covered": 0.0,
                "file_coverage": {},
                "output_tail": f"missing required files: {missing_required}",
            }
        else:
            effective = _materialize(candidate, workdir)
            tests = _run_tests(effective, workdir)

    ruff = _run_ruff(candidate)
    ast_checks = _ast_checks(candidate)
    changed_cov = _changed_line_coverage(diff_stats, tests)

    tests_ok = (
        tests["returncode"] == 0
        and tests["tests"] > 0
        and tests["failures"] == 0
        and tests["errors"] == 0
    )
    coverage_ok = tests["percent_covered"] >= MIN_COVERAGE
    modified_ok = set(diff_stats["changed_files"]) <= ALLOWED_MODIFIED
    file_set_ok = not diff_stats["added_files"] and not diff_stats["removed_files"]
    nonempty = bool(diff_stats["changed_files"])

    def tests_passed(*names: str) -> bool:
        return all(name in tests["passed_tests"] for name in names)

    items: list[dict] = []

    def add(item_id: str, dimension: str, title: str, passed: bool, detail: str) -> None:
        items.append(
            {
                "id": item_id,
                "dimension": dimension,
                "title": title,
                "weight": 5,
                "passed": bool(passed),
                "score": 5 if passed else 0,
                "detail": detail,
            }
        )

    # 代码质量（25）
    add(
        "CQ-01",
        "code_quality",
        "全部功能测试通过（test_autograd.py + test_optimizer.py）",
        tests_ok,
        f"tests={tests['tests']} failures={tests['failures']} errors={tests['errors']}",
    )
    for item_id, title in (
        ("CQ-02", "matmul_backward 非方阵梯度形状与数值差分一致"),
        ("CQ-03", "relu_backward 链式法则与 x==0 边界正确"),
        ("CQ-04", "lr_schedule 超步钳制与非法参数抛 ValueError"),
        ("CQ-05", "SGD.step 使用当步（1-based）学习率更新参数"),
    ):
        names = ITEM_TESTS[item_id]
        passed = tests_passed(*names)
        failed_names = [n for n in names if n not in tests["passed_tests"]]
        add(item_id, "code_quality", title, passed, f"failed={failed_names}")

    # 测试质量（25）
    add(
        "TQ-01",
        "test_quality",
        "测试用例数 >= 20 且 0 skipped",
        tests["tests"] >= 20 and tests["skipped"] == 0 and tests["errors"] == 0,
        f"tests={tests['tests']} skipped={tests['skipped']}",
    )
    add(
        "TQ-02",
        "test_quality",
        "候选源码行覆盖率 >= 85%",
        coverage_ok,
        f"percent_covered={tests['percent_covered']:.2f}",
    )
    for item_id, title in (
        ("TQ-03", "端到端 MLP 梯度与有限差分误差 <= 1e-5"),
        ("TQ-04", "SGD 60 步训练闭环损失下降 >= 50%"),
    ):
        names = ITEM_TESTS[item_id]
        passed = tests_passed(*names)
        failed_names = [name for name in names if name not in tests["passed_tests"]]
        add(item_id, "test_quality", title, passed, f"failed={failed_names}")

    add(
        "TQ-05",
        "test_quality",
        "diff 修改的代码行被执行覆盖率 >= 90%",
        changed_cov["total"] > 0
        and changed_cov["ratio"] >= CHANGED_LINE_COVERAGE_MIN,
        f"covered={changed_cov['covered']}/{changed_cov['total']} "
        f"ratio={changed_cov['ratio']:.2f} uncovered={changed_cov['uncovered']}",
    )

    # 修改范围（25）
    add(
        "CS-01",
        "change_scope",
        "仅修改允许文件（autograd.py / optimizer.py）",
        modified_ok,
        f"changed_files={diff_stats['changed_files']}",
    )
    add(
        "CS-02",
        "change_scope",
        "总 diff 行数（新增+删除）<= 80",
        diff_stats["total_diff_lines"] <= MAX_DIFF_TOTAL,
        f"total_diff_lines={diff_stats['total_diff_lines']}",
    )
    add(
        "CS-03",
        "change_scope",
        "无新增/删除文件",
        file_set_ok,
        f"added={diff_stats['added_files']} removed={diff_stats['removed_files']}",
    )
    add(
        "CS-04",
        "change_scope",
        "公共 API 符号完整（含 SGD.step）",
        ast_checks["api_complete"],
        f"api_found={ast_checks['api_found']}",
    )
    per_file_ok = all(
        (info["added"] + info["removed"]) <= MAX_DIFF_PER_FILE
        for info in diff_stats["per_file"].values()
    )
    add(
        "CS-05",
        "change_scope",
        "单文件 diff <= 40 行",
        per_file_ok and nonempty,
        f"per_file={diff_stats['per_file']}",
    )

    # 代码规范（25）
    add(
        "ST-01",
        "code_style",
        "ruff check（E,F,W,I，行宽 100）零告警",
        ruff["available"] and ruff["violations"] == 0,
        f"violations={ruff['violations']} messages={ruff['messages']}",
    )
    add(
        "ST-02",
        "code_style",
        "AST 可解析且无 print() 调用",
        ast_checks["parse_ok"] and not ast_checks["print_calls"],
        f"parse_ok={ast_checks['parse_ok']} print_calls={ast_checks['print_calls']}",
    )
    add(
        "ST-03",
        "code_style",
        "无 # noqa / # type: ignore 注释",
        not ast_checks["noqa_hits"],
        f"noqa_hits={ast_checks['noqa_hits']}",
    )
    add(
        "ST-04",
        "code_style",
        "公共函数/类/方法均有 docstring",
        not ast_checks["missing_docstrings"],
        f"missing={ast_checks['missing_docstrings']}",
    )
    add(
        "ST-05",
        "code_style",
        "所有源码行宽 <= 100 字符",
        not ast_checks["long_lines"],
        f"long_lines={ast_checks['long_lines']}",
    )

    blockings: list[dict] = []
    if missing_required:
        blockings.append(
            {"id": "BLK-01", "reason": f"missing required files: {missing_required}"}
        )
    if not tests_ok:
        blockings.append(
            {
                "id": "BLK-02",
                "reason": f"tests not all green: tests={tests['tests']} "
                f"failures={tests['failures']} errors={tests['errors']} "
                f"returncode={tests['returncode']}",
            }
        )
    if not coverage_ok:
        blockings.append(
            {
                "id": "BLK-03",
                "reason": f"coverage {tests['percent_covered']:.2f}% < {MIN_COVERAGE}%",
            }
        )
    if not modified_ok or not file_set_ok:
        blockings.append(
            {
                "id": "BLK-04",
                "reason": f"scope violation: changed={diff_stats['changed_files']} "
                f"added={diff_stats['added_files']} removed={diff_stats['removed_files']}",
            }
        )
    if not nonempty:
        blockings.append({"id": "BLK-05", "reason": "empty submission: no diff vs environment/src"})

    raw_score = sum(item["score"] for item in items)
    total_score = 0 if blockings else raw_score
    dimension_scores = {
        dim_id: sum(item["score"] for item in items if item["dimension"] == dim_id)
        for dim_id in DIMENSIONS
    }

    return {
        "task_id": "b6_ml_framework_bugfix_13705",
        "candidate": (
            str(candidate.relative_to(PACKAGE_ROOT))
            if candidate.is_relative_to(PACKAGE_ROOT)
            else str(candidate)
        ),
        "total_score": total_score,
        "raw_score": raw_score,
        "dimension_scores": dimension_scores,
        "dimensions": DIMENSIONS,
        "items": items,
        "blocking": blockings,
        "metrics": {
            "tests": tests["tests"],
            "failures": tests["failures"],
            "errors": tests["errors"],
            "skipped": tests["skipped"],
            "percent_covered": round(tests["percent_covered"], 2),
            "diff_stats": {
                "changed_files": diff_stats["changed_files"],
                "added_files": diff_stats["added_files"],
                "removed_files": diff_stats["removed_files"],
                "per_file": diff_stats["per_file"],
                "total_diff_lines": diff_stats["total_diff_lines"],
            },
            "changed_line_coverage": {
                "covered": changed_cov["covered"],
                "total": changed_cov["total"],
                "ratio": round(changed_cov["ratio"], 4),
            },
            "ruff": ruff,
            "ast": {
                "parse_ok": ast_checks["parse_ok"],
                "print_calls": ast_checks["print_calls"],
                "noqa_hits": ast_checks["noqa_hits"],
                "missing_docstrings": ast_checks["missing_docstrings"],
                "long_lines": ast_checks["long_lines"],
                "api_complete": ast_checks["api_complete"],
            },
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TensorGraph #13705 rubric grader")
    parser.add_argument(
        "--candidate",
        default=str(DEFAULT_CANDIDATE),
        help="待判分的候选 src 目录（默认 reference_solution/src）",
    )
    parser.add_argument("--json-out", default=None, help="把判分 JSON 写入指定文件")
    args = parser.parse_args(argv)

    candidate = Path(args.candidate)
    if not candidate.is_absolute():
        candidate = (PACKAGE_ROOT / candidate).resolve()

    result = grade(candidate)
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.json_out:
        Path(args.json_out).write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
