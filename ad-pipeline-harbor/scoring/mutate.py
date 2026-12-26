#!/usr/bin/env python3
"""对参考解 pipeline.py 做 AST 变异测试并生成可复核报告。

用法:
    python3 scoring/mutate.py --solution solution --tests tests/test_pipeline.py \
        --report tests/mutation_report.md --json tests/mutation_results.json
"""
from __future__ import annotations

import argparse
import ast
import copy
import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

OP_NAMES = {
    ast.Lt: "<",
    ast.LtE: "<=",
    ast.Gt: ">",
    ast.GtE: ">=",
    ast.Eq: "==",
    ast.NotEq: "!=",
    ast.Is: "is",
    ast.IsNot: "is not",
    ast.In: "in",
    ast.NotIn: "not in",
    ast.Add: "+",
    ast.Sub: "-",
    ast.Mult: "*",
    ast.Div: "/",
    ast.Mod: "%",
    ast.And: "and",
    ast.Or: "or",
}
COMPARE_SWAPS = {
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.Is: ast.IsNot,
    ast.IsNot: ast.Is,
    ast.In: ast.NotIn,
    ast.NotIn: ast.In,
}
BINOP_SWAPS = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult}
BOOLOP_SWAPS = {ast.And: ast.Or, ast.Or: ast.And}


class Collector(ast.NodeVisitor):
    def __init__(self) -> None:
        self.items: list[dict] = []

    def visit_Compare(self, node: ast.Compare) -> None:
        for index, op in enumerate(node.ops):
            if type(op) in COMPARE_SWAPS:
                new_type = COMPARE_SWAPS[type(op)]
                self.items.append(
                    {
                        "node_type": "Compare",
                        "index": index,
                        "line": node.lineno,
                        "col": node.col_offset,
                        "operator": f"Compare {OP_NAMES[type(op)]}->{OP_NAMES[new_type]}",
                        "original": ast.unparse(node),
                        "new_type": new_type.__name__,
                    }
                )
        self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp) -> None:
        if type(node.op) in BINOP_SWAPS:
            new_type = BINOP_SWAPS[type(node.op)]
            self.items.append(
                {
                    "node_type": "BinOp",
                    "index": 0,
                    "line": node.lineno,
                    "col": node.col_offset,
                    "operator": f"BinOp {OP_NAMES[type(node.op)]}->{OP_NAMES[new_type]}",
                    "original": ast.unparse(node),
                    "new_type": new_type.__name__,
                }
            )
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        if type(node.op) in BOOLOP_SWAPS:
            new_type = BOOLOP_SWAPS[type(node.op)]
            self.items.append(
                {
                    "node_type": "BoolOp",
                    "index": 0,
                    "line": node.lineno,
                    "col": node.col_offset,
                    "operator": f"BoolOp {OP_NAMES[type(node.op)]}->{OP_NAMES[new_type]}",
                    "original": ast.unparse(node),
                    "new_type": new_type.__name__,
                }
            )
        self.generic_visit(node)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> None:
        if isinstance(node.op, ast.Not):
            self.items.append(
                {
                    "node_type": "UnaryOp",
                    "index": 0,
                    "line": node.lineno,
                    "col": node.col_offset,
                    "operator": "UnaryOp RemoveNot",
                    "original": ast.unparse(node),
                    "new_type": "remove_not",
                }
            )
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        value = node.value
        if isinstance(value, bool):
            new_value = not value
            operator = f"Const Bool {value}->{new_value}"
        elif isinstance(value, int):
            if value == 0:
                new_value = 1
            elif value == 1:
                new_value = 0
            else:
                new_value = value - 1
            operator = f"Const Int {value}->{new_value}"
        elif isinstance(value, float):
            if value == 0.0:
                new_value = 1.0
            elif value == 1.0:
                new_value = 0.0
            else:
                new_value = value - 1.0
            operator = f"Const Float {value}->{new_value}"
        else:
            return
        self.items.append(
            {
                "node_type": "Constant",
                "index": 0,
                "line": node.lineno,
                "col": node.col_offset,
                "operator": operator,
                "original": ast.unparse(node),
                "new_type": repr(new_value),
                "new_value": new_value,
            }
        )


class Mutator(ast.NodeTransformer):
    def __init__(self, candidate: dict) -> None:
        self.candidate = candidate
        self.mutated_node: ast.AST | None = None

    def _match(self, node: ast.AST) -> bool:
        c = self.candidate
        return (
            type(node).__name__ == c["node_type"]
            and getattr(node, "lineno", None) == c["line"]
            and getattr(node, "col_offset", None) == c["col"]
        )

    def visit_Compare(self, node: ast.Compare) -> ast.AST:
        if self._match(node):
            ops = list(node.ops)
            ops[self.candidate["index"]] = getattr(ast, self.candidate["new_type"])()
            new_node = ast.Compare(left=node.left, ops=ops, comparators=node.comparators)
            new_node = ast.copy_location(new_node, node)
            self.mutated_node = new_node
            return new_node
        return self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        if self._match(node):
            new_node = ast.BinOp(
                left=node.left,
                op=getattr(ast, self.candidate["new_type"])(),
                right=node.right,
            )
            new_node = ast.copy_location(new_node, node)
            self.mutated_node = new_node
            return new_node
        return self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> ast.AST:
        if self._match(node):
            new_node = ast.BoolOp(
                op=getattr(ast, self.candidate["new_type"])(),
                values=node.values,
            )
            new_node = ast.copy_location(new_node, node)
            self.mutated_node = new_node
            return new_node
        return self.generic_visit(node)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.AST:
        if self._match(node) and isinstance(node.op, ast.Not):
            new_node = node.operand
            self.mutated_node = new_node
            return new_node
        return self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        if self._match(node):
            new_node = ast.Constant(value=self.candidate["new_value"])
            new_node = ast.copy_location(new_node, node)
            self.mutated_node = new_node
            return new_node
        return node


def generate_candidates(source: str) -> list[dict]:
    tree = ast.parse(source)
    collector = Collector()
    collector.visit(tree)
    items = sorted(collector.items, key=lambda c: (c["line"], c["col"], c["index"], c["operator"]))
    for idx, item in enumerate(items, start=1):
        item["id"] = idx
    return items


def apply_candidate(source: str, candidate: dict) -> tuple[str, str] | None:
    tree = ast.parse(source)
    mutator = Mutator(candidate)
    mutated = mutator.visit(tree)
    ast.fix_missing_locations(mutated)
    mutated_source = ast.unparse(mutated) + "\n"
    try:
        compile(mutated_source, "pipeline.py", "exec")
    except SyntaxError:
        return None
    snippet = ast.unparse(mutator.mutated_node) if mutator.mutated_node is not None else "<unknown>"
    return mutated_source, snippet


def run_mutant(
    root: Path,
    solution_dir: Path,
    rel_target: Path,
    tests: list[str],
    mutated_source: str,
    timeout: float,
) -> tuple[bool, str, int | None, float]:
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="adpipeline-mutant-") as tmp:
        work = Path(tmp) / "solution"
        shutil.copytree(solution_dir, work)
        target = work / rel_target
        target.write_text(mutated_source, encoding="utf-8")
        env = os.environ.copy()
        env["SOLUTION_DIR"] = str(work)
        env["AD_PIPELINE_JUDGE_ACTIVE"] = "1"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env.pop("AD_PIPELINE_ROUNDS", None)
        env.pop("AD_PIPELINE_SEED_PATH", None)
        cmd = [sys.executable, "-m", "pytest", *tests, "-q", "-p", "no:cacheprovider", "--tb=no"]
        try:
            completed = subprocess.run(
                cmd,
                cwd=str(root),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            killed = completed.returncode != 0
            lines = [line for line in (completed.stdout + completed.stderr).splitlines() if line.strip()]
            summary = lines[-1].strip() if lines else f"returncode={completed.returncode}"
            return killed, summary, completed.returncode, time.perf_counter() - started
        except subprocess.TimeoutExpired:
            return True, f"timeout>{timeout}s", None, time.perf_counter() - started


def render_report(
    results: list[dict],
    target_rel: str,
    tests: list[str],
    command: str,
    notes: dict[str, str],
) -> tuple[str, dict]:
    total = len(results)
    killed = sum(1 for r in results if r["killed"])
    survived = total - killed
    rate = (killed / total * 100.0) if total else 0.0
    summary = {
        "target": target_rel,
        "tests": tests,
        "total": total,
        "killed": killed,
        "survived": survived,
        "kill_rate_percent": round(rate, 2),
        "python": platform.python_version(),
        "pytest": importlib.metadata.version("pytest"),
        "platform": platform.platform(),
        "command": command,
    }
    lines = [
        "# 变异测试报告",
        "",
        f"- 被测文件：`{target_rel}`",
        f"- 判分测试：{', '.join(f'`{t}`' for t in tests)}",
        f"- 环境：Python {summary['python']} / pytest {summary['pytest']} / {summary['platform']}",
        f"- 运行命令：`{command}`",
        f"- 汇总：共 {total} 个变异体，杀死 {killed} 个，存活 {survived} 个，杀死率 **{rate:.1f}%**",
        "",
        "| 序号 | 变异算子 | 变异点 | 是否被杀 | 备注 |",
        "|---|---|---|---|---|",
    ]
    for r in results:
        note = r["summary"]
        if not r["killed"]:
            note = notes.get(r["key"], "存活：测试未覆盖或等价变异体（需人工说明）")
        note = str(note).replace("|", "\\|").replace("\n", " ")
        point = f"`{target_rel}:{r['line']}:{r['col']}` `{r['original']}` → `{r['mutated']}`"
        point = point.replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| {r['id']} | {r['operator']} | {point} | {'是' if r['killed'] else '否'} | {note} |"
        )
    lines.append("")
    return "\n".join(lines), {"summary": summary, "mutants": results}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="pipeline.py AST 变异测试")
    parser.add_argument("--solution", default="solution")
    parser.add_argument("--target", default="solution/pipeline.py")
    parser.add_argument("--tests", nargs="+", default=["tests/test_pipeline.py"])
    parser.add_argument("--report", default="tests/mutation_report.md")
    parser.add_argument("--json", default="tests/mutation_results.json")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--notes", default=None, help="可选 JSON：{变异体 key: 人工备注}")
    args = parser.parse_args(argv)

    solution_dir = Path(args.solution)
    if not solution_dir.is_absolute():
        candidate = (Path.cwd() / solution_dir).resolve()
        solution_dir = candidate if candidate.exists() else (ROOT / solution_dir).resolve()
    target_path = Path(args.target)
    if not target_path.is_absolute():
        candidate = (Path.cwd() / target_path).resolve()
        target_path = candidate if candidate.exists() else (ROOT / target_path).resolve()
    rel_target = target_path.relative_to(solution_dir)
    display_target = (
        target_path.relative_to(ROOT).as_posix() if target_path.is_relative_to(ROOT) else str(target_path)
    )

    notes = {}
    if args.notes:
        note_path = Path(args.notes)
        if not note_path.is_absolute():
            note_path = (Path.cwd() / note_path).resolve()
        if note_path.is_file():
            notes = json.loads(note_path.read_text(encoding="utf-8"))

    source = target_path.read_text(encoding="utf-8")
    candidates = generate_candidates(source)
    results: list[dict] = []
    for candidate in candidates:
        applied = apply_candidate(source, candidate)
        if applied is None:
            continue
        mutated_source, mutated_snippet = applied
        killed, run_summary, returncode, duration = run_mutant(
            ROOT, solution_dir, rel_target, args.tests, mutated_source, args.timeout
        )
        key = f"{display_target}:{candidate['line']}:{candidate['col']}:{candidate['operator']}"
        results.append(
            {
                "id": candidate["id"],
                "key": key,
                "operator": candidate["operator"],
                "line": candidate["line"],
                "col": candidate["col"],
                "original": candidate["original"],
                "mutated": mutated_snippet,
                "killed": killed,
                "returncode": returncode,
                "duration_ms": round(duration * 1000.0, 1),
                "summary": run_summary,
            }
        )

    rel_solution = solution_dir.relative_to(ROOT).as_posix() if solution_dir.is_relative_to(ROOT) else str(solution_dir)
    command = (
        f"python3 scoring/mutate.py --solution {rel_solution} --tests {' '.join(args.tests)} "
        f"--report {args.report} --json {args.json}"
    )
    report_md, payload = render_report(results, display_target, args.tests, command, notes)
    report_path = Path(args.report)
    if not report_path.is_absolute():
        report_path = (Path.cwd() / report_path).resolve()
    json_path = Path(args.json)
    if not json_path.is_absolute():
        json_path = (Path.cwd() / json_path).resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report_md, encoding="utf-8")
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    s = payload["summary"]
    print(
        f"mutation testing: total={s['total']} killed={s['killed']} survived={s['survived']} "
        f"kill_rate={s['kill_rate_percent']}%"
    )
    return 0 if s["total"] >= 10 and s["kill_rate_percent"] >= 80.0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
