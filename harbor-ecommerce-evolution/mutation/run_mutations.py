"""AST-based mutation testing harness for the reference solution.

Generates arithmetic, boundary and condition-inversion mutants for every
``solution/*.py`` file, runs the behavioural grading tests against each
mutant in an isolated temporary copy, and writes:

  * ``mutation-results.json`` (machine-readable)
  * ``mutation-report.md``   (human-readable, one row per mutant)

The harness does not require ``mutmut`` (which is not available offline);
it applies the same operator families directly on the Python AST and uses
``HARBOR_SOLUTION_DIR`` (honoured by ``tests/conftest.py``) to redirect
``import solution`` to each mutant copy.
"""
from __future__ import annotations

import argparse
import ast
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

TASK_ROOT = pathlib.Path(__file__).resolve().parents[1]
SOLUTION_DIR = TASK_ROOT / "solution"
FUNCTIONAL_TESTS = [
    "tests/test_config.py",
    "tests/test_inventory.py",
    "tests/test_ledger.py",
    "tests/test_migration.py",
    "tests/test_txn.py",
]

ARITH = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Add}
BOUNDARY = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt}
CONDITION = {
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.Is: ast.IsNot,
    ast.IsNot: ast.Is,
}
BOOLOP = {ast.And: ast.Or, ast.Or: ast.And}


def _describe_node(node: ast.AST) -> str:
    try:
        return ast.unparse(node)
    except Exception:  # pragma: no cover - defensive
        return type(node).__name__


class CandidateCollector(ast.NodeVisitor):
    """Collect mutable nodes in deterministic DFS preorder."""

    def __init__(self) -> None:
        self.candidates: list[dict] = []

    def visit_BinOp(self, node: ast.BinOp) -> None:
        if type(node.op) in ARITH:
            self.candidates.append(
                {
                    "operator": "arithmetic",
                    "kind": "binop",
                    "old": type(node.op).__name__,
                    "new": ARITH[type(node.op)].__name__,
                }
            )
        self.generic_visit(node)

    def visit_Compare(self, node: ast.Compare) -> None:
        if len(node.ops) == 1:
            op = node.ops[0]
            if type(op) in BOUNDARY:
                self.candidates.append(
                    {
                        "operator": "boundary",
                        "kind": "compare",
                        "old": type(op).__name__,
                        "new": BOUNDARY[type(op)].__name__,
                    }
                )
            elif type(op) in CONDITION:
                self.candidates.append(
                    {
                        "operator": "condition_inversion",
                        "kind": "compare",
                        "old": type(op).__name__,
                        "new": CONDITION[type(op)].__name__,
                    }
                )
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        if type(node.op) in BOOLOP:
            self.candidates.append(
                {
                    "operator": "condition_inversion",
                    "kind": "boolop",
                    "old": type(node.op).__name__,
                    "new": BOOLOP[type(node.op)].__name__,
                }
            )
        self.generic_visit(node)


class Mutator(ast.NodeTransformer):
    """Apply exactly the candidate at ``target_index`` in the same DFS order."""

    def __init__(self, target_index: int) -> None:
        self.target_index = target_index
        self.seen = 0
        self.applied = False

    def _maybe_mutate(self, node, table, compare: bool = False) -> None:
        index = self.seen
        self.seen += 1
        if index == self.target_index:
            if compare:
                old_cls = type(node.ops[0])
                node.ops[0] = table[old_cls]()
            else:
                old_cls = type(node.op)
                node.op = table[old_cls]()
            self.applied = True

    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        if type(node.op) in ARITH:
            self._maybe_mutate(node, ARITH)
        return self.generic_visit(node)

    def visit_Compare(self, node: ast.Compare) -> ast.AST:
        if len(node.ops) == 1:
            op = node.ops[0]
            if type(op) in BOUNDARY:
                self._maybe_mutate(node, BOUNDARY, compare=True)
            elif type(op) in CONDITION:
                self._maybe_mutate(node, CONDITION, compare=True)
        return self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> ast.AST:
        if type(node.op) in BOOLOP:
            self._maybe_mutate(node, BOOLOP)
        return self.generic_visit(node)


def _node_snippet(tree: ast.AST, target_index: int) -> str:
    collector = CandidateCollector()
    collector.visit(tree)
    if target_index >= len(collector.candidates):
        return ""
    # Collect actual node objects alongside metadata for snippet extraction.
    found: list[ast.AST] = []

    class Grab(ast.NodeVisitor):
        def visit_BinOp(self, node):
            if type(node.op) in ARITH:
                found.append(node)
            self.generic_visit(node)

        def visit_Compare(self, node):
            if len(node.ops) == 1 and (
                type(node.ops[0]) in BOUNDARY or type(node.ops[0]) in CONDITION
            ):
                found.append(node)
            self.generic_visit(node)

        def visit_BoolOp(self, node):
            if type(node.op) in BOOLOP:
                found.append(node)
            self.generic_visit(node)

    Grab().visit(tree)
    return _describe_node(found[target_index])


def generate_mutants(solution_dir: pathlib.Path | None = None) -> list[dict]:
    root = pathlib.Path(solution_dir) if solution_dir else SOLUTION_DIR
    mutants: list[dict] = []
    for path in sorted(root.glob("*.py")):
        if path.name == "__init__.py":
            continue
        source = path.read_text(encoding="utf-8")
        parsed = ast.parse(source, filename=str(path))
        collector = CandidateCollector()
        collector.visit(parsed)
        for index, meta in enumerate(collector.candidates):
            fresh = ast.parse(source, filename=str(path))
            before = _node_snippet(fresh, index)
            mutator = Mutator(index)
            mutated = mutator.visit(fresh)
            if not mutator.applied:
                continue
            ast.fix_missing_locations(mutated)
            after = _node_snippet(mutated, index)
            mutants.append(
                {
                    "file": f"solution/{path.name}",
                    "line": _node_lineno(parsed, index),
                    "operator": meta["operator"],
                    "description": f"{meta['old']}->{meta['new']}: {before}  ==>  {after}",
                    "before": before,
                    "after": after,
                    "mutated_source": ast.unparse(mutated),
                }
            )
    for number, mutant in enumerate(mutants, start=1):
        mutant["id"] = f"M{number:03d}"
    return mutants


def _node_lineno(tree: ast.AST, target_index: int) -> int:
    found: list[ast.AST] = []

    class Grab(ast.NodeVisitor):
        def visit_BinOp(self, node):
            if type(node.op) in ARITH:
                found.append(node)
            self.generic_visit(node)

        def visit_Compare(self, node):
            if len(node.ops) == 1 and (
                type(node.ops[0]) in BOUNDARY or type(node.ops[0]) in CONDITION
            ):
                found.append(node)
            self.generic_visit(node)

        def visit_BoolOp(self, node):
            if type(node.op) in BOOLOP:
                found.append(node)
            self.generic_visit(node)

    Grab().visit(tree)
    return int(getattr(found[target_index], "lineno", 0))


def _run_pytest(env_extra: dict[str, str], timeout: int) -> tuple[int, str, float, bool]:
    env = os.environ.copy()
    env.update(env_extra)
    started = time.perf_counter()
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-x", "--tb=no", "-p", "no:cacheprovider", *FUNCTIONAL_TESTS],
            cwd=str(TASK_ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return proc.returncode, (proc.stdout + proc.stderr).strip(), (time.perf_counter() - started) * 1000, False
    except subprocess.TimeoutExpired as exc:
        output = ((exc.stdout or "") + (exc.stderr or ""))
        if isinstance(output, bytes):
            output = output.decode("utf-8", "replace")
        return 124, output.strip(), (time.perf_counter() - started) * 1000, True


def _summary_line(output: str) -> str:
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    return lines[-1] if lines else ""


def run_mutation(timeout: int = 120, limit: int | None = None) -> dict:
    mutants = generate_mutants()
    if limit is not None:
        mutants = mutants[:limit]
    baseline_code, baseline_output, baseline_ms, baseline_timeout = _run_pytest({}, timeout)
    baseline_passed = baseline_code == 0 and not baseline_timeout
    report: dict = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "tool": "mutation/run_mutations.py (AST operator injection; mutmut-compatible operators)",
        "scope": FUNCTIONAL_TESTS,
        "baseline": {
            "passed": baseline_passed,
            "returncode": baseline_code,
            "duration_ms": round(baseline_ms, 1),
            "summary": _summary_line(baseline_output),
        },
        "total_mutants": len(mutants),
        "killed": 0,
        "survived": 0,
        "mutation_score": 0.0,
        "operators": {},
        "mutants": [],
    }
    if not baseline_passed:
        print("Baseline failed; aborting mutation run", file=sys.stderr)
        print(baseline_output, file=sys.stderr)
        return report

    with tempfile.TemporaryDirectory(prefix="harbor_mut_") as tmp:
        tmp_root = pathlib.Path(tmp)
        mutant_solution = tmp_root / "solution"
        shutil.copytree(SOLUTION_DIR, mutant_solution)
        pristine = {
            path.name: path.read_text(encoding="utf-8") for path in sorted(SOLUTION_DIR.glob("*.py"))
        }
        env_extra = {"HARBOR_SOLUTION_DIR": str(tmp_root)}
        for mutant in mutants:
            file_name = pathlib.Path(mutant["file"]).name
            (mutant_solution / file_name).write_text(mutant.pop("mutated_source"), encoding="utf-8")
            code, output, duration_ms, timed_out = _run_pytest(env_extra, timeout)
            status = "killed" if (code != 0 and not timed_out) else ("timeout" if timed_out else "survived")
            if status == "timeout":
                status = "killed"  # non-terminating mutant does not pass the suite
            mutant["status"] = status
            mutant["duration_ms"] = round(duration_ms, 1)
            mutant["returncode"] = code
            mutant["summary"] = _summary_line(output)
            mutant["detail"] = output[-600:]
            # Restore pristine file contents before the next mutant.
            (mutant_solution / file_name).write_text(pristine[file_name], encoding="utf-8")
            report["mutants"].append(mutant)
            print(
                f"{mutant['id']} {mutant['operator']:20s} {mutant['file']}:{mutant['line']} -> {status}",
                flush=True,
            )

    killed = sum(1 for item in report["mutants"] if item["status"] == "killed")
    survived = sum(1 for item in report["mutants"] if item["status"] == "survived")
    report["killed"] = killed
    report["survived"] = survived
    report["total_mutants"] = len(report["mutants"])
    report["mutation_score"] = (killed / len(report["mutants"])) if report["mutants"] else 0.0
    for operator in ("arithmetic", "boundary", "condition_inversion"):
        subset = [item for item in report["mutants"] if item["operator"] == operator]
        killed_subset = sum(1 for item in subset if item["status"] == "killed")
        report["operators"][operator] = {
            "total": len(subset),
            "killed": killed_subset,
            "survived": len(subset) - killed_subset,
            "detection_rate": (killed_subset / len(subset)) if subset else 0.0,
        }
    return report


def write_report(report: dict) -> None:
    json_path = TASK_ROOT / "mutation-results.json"
    md_path = TASK_ROOT / "mutation-report.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines: list[str] = []
    lines.append("# 变异测试报告（mutation-report.md）")
    lines.append("")
    lines.append(f"- 生成时间（UTC）：`{report['generated_at']}`")
    lines.append(f"- 变异工具：`{report['tool']}`")
    lines.append(f"- 执行范围：{', '.join(f'`{item}`' for item in report['scope'])}")
    lines.append(
        f"- 基线（未变异参考解）：`{report['baseline']['summary']}`，"
        f"passed={report['baseline']['passed']}，耗时 {report['baseline']['duration_ms']} ms"
    )
    lines.append(f"- 变异体总数：**{report['total_mutants']}**")
    lines.append(f"- 被杀死（killed）：**{report['killed']}**")
    lines.append(f"- 存活（survived）：**{report['survived']}**")
    lines.append(f"- **缺陷检出率（mutation score）：{report['mutation_score']:.2%}**（门槛：≥ 80%）")
    lines.append("")
    lines.append("## 按变异算子统计")
    lines.append("")
    lines.append("| 变异算子 | 总数 | killed | survived | 检出率 |")
    lines.append("|---|---:|---:|---:|---:|")
    for operator in ("arithmetic", "boundary", "condition_inversion"):
        stats = report["operators"].get(operator, {})
        lines.append(
            f"| {operator} | {stats.get('total', 0)} | {stats.get('killed', 0)} | "
            f"{stats.get('survived', 0)} | {stats.get('detection_rate', 0.0):.2%} |"
        )
    lines.append("")
    lines.append("## 逐变异体明细")
    lines.append("")
    lines.append("| ID | 算子 | 文件:行 | 变异（原表达式 ==> 变异表达式） | 状态 | 耗时(ms) | 测试摘要 |")
    lines.append("|---|---|---|---|---|---:|---|")
    for item in report["mutants"]:
        desc = item["description"].replace("|", "\\|").replace("\n", " ")
        summary = item["summary"].replace("|", "\\|")
        lines.append(
            f"| {item['id']} | {item['operator']} | `{item['file']}:{item['line']}` | "
            f"`{desc}` | {item['status']} | {item['duration_ms']} | `{summary}` |"
        )
    lines.append("")
    lines.append("## 复跑命令")
    lines.append("")
    lines.append("```bash")
    lines.append("cd harbor-ecommerce-evolution")
    lines.append("python -m mutation.run_mutations")
    lines.append("```")
    lines.append("")
    lines.append("机器可读结果：`mutation-results.json`（逐变异体含 `status` / `operator` / `detail`）。")
    lines.append("")
    md_path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate and run AST mutants")
    parser.add_argument("--timeout", type=int, default=120, help="per-mutant pytest timeout seconds")
    parser.add_argument("--limit", type=int, default=None, help="optional cap for quick trials")
    parser.add_argument("--dry-run", action="store_true", help="only list generated mutants")
    args = parser.parse_args(argv)
    if args.dry_run:
        mutants = generate_mutants()
        print(json.dumps([{k: v for k, v in m.items() if k != "mutated_source"} for m in mutants], ensure_ascii=False, indent=2))
        return 0
    report = run_mutation(timeout=args.timeout, limit=args.limit)
    write_report(report)
    print(
        f"mutation_score={report['mutation_score']:.2%} "
        f"killed={report['killed']}/{report['total_mutants']}",
        flush=True,
    )
    return 0 if report["baseline"]["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
