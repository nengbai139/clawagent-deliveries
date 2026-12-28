"""从 `.mutmut-cache` 生成 tests/mutation_report.md 与 tests/mutation_results.json。

用法（在 mutmut run 完成后）：
    python3 scripts/mutation_report.py
"""

from __future__ import annotations

import ast
import difflib
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".mutmut-cache"
RESULTS_JSON = ROOT / "tests" / "mutation_results.json"
REPORT_MD = ROOT / "tests" / "mutation_report.md"
THRESHOLD = 2
TARGET = "solution/migrate_and_backfill.py"

STATUS_MAP = {
    "ok_killed": "killed",
    "bad_survived": "survived",
    "ok_suspicious": "suspicious",
    "bad_timeout": "timeout",
    "skipped": "skipped",
    "untested": "untested",
}


def function_ranges(source: str) -> list[tuple[int, int, str]]:
    tree = ast.parse(source)
    ranges: list[tuple[int, int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = node.lineno
            end = getattr(node, "end_lineno", node.lineno)
            ranges.append((start, end, node.name))
    return sorted(ranges)


def enclosing_function(ranges: list[tuple[int, int, str]], line_number: int) -> str:
    best = ("<module>", 0)
    for start, end, name in ranges:
        if start <= line_number <= end and end - start >= best[1]:
            best = (name, end - start)
    return best[0]


def classify(original: str, mutated: str) -> str:
    if original == mutated:
        return "未生成差异"
    if re.search(r"['\"]", original) or re.search(r"['\"]", mutated):
        if re.sub(r"\d+", "N", original) != re.sub(r"\d+", "N", mutated):
            pass
    # 字符串内容变化
    if re.findall(r"'[^']*'|\"[^\"]*\"", original) != re.findall(r"'[^']*'|\"[^\"]*\"", mutated):
        return "字符串常量"
    # 数值常量变化
    if re.findall(r"\b\d+(?:\.\d+)?\b", original) != re.findall(r"\b\d+(?:\.\d+)?\b", mutated):
        return "数值常量"
    # 布尔字面量 / 取反
    if re.sub(r"\bnot\b", "", original) != re.sub(r"\bnot\b", "", mutated):
        return "布尔/取反"
    if ("True" in original) != ("True" in mutated) or ("False" in original) != ("False" in mutated):
        return "布尔/取反"
    # 逻辑运算
    if re.sub(r"\b(and|or)\b", "LOGIC", original) != re.sub(r"\b(and|or)\b", "LOGIC", mutated):
        return "逻辑运算"
    # 比较运算
    cmp_re = r"(==|!=|<=|>=|<|>|\bis\b|\bin\b)"
    if re.sub(cmp_re, "CMP", original) != re.sub(cmp_re, "CMP", mutated):
        return "比较运算"
    # 算术运算
    ar_re = r"(\+|-|\*|/|%|//|\*\*)"
    if re.sub(ar_re, "ARITH", original) != re.sub(ar_re, "ARITH", mutated):
        return "算术运算"
    if "None" in mutated and "None" not in original:
        return "名称/None 替换"
    if original.replace(" ", "") != mutated.replace(" ", ""):
        return "语法/名称替换"
    return "其他"


def compute_mutation_diff(source: str, rel_line: str, index: int, line_number: int) -> tuple[str, str]:
    """用 mutmut 的变异引擎还原该 mutant 的原始行与变异行。"""
    try:
        from mutmut import Context, RelativeMutationID, mutate
    except Exception as exc:  # pragma: no cover
        return rel_line, f"<unavailable: {exc}>"
    context = Context(
        source=source,
        mutation_id=RelativeMutationID(line=rel_line, index=index, line_number=line_number),
        dict_synonyms=[],
        filename=TARGET,
    )
    try:
        mutated_source, count = mutate(context)
    except Exception as exc:  # pragma: no cover
        return rel_line, f"<mutation-error: {exc}>"
    if not count or mutated_source == source:
        return rel_line, rel_line
    old_lines = source.splitlines()
    new_lines = mutated_source.splitlines()
    removed = [
        ln[1:]
        for ln in difflib.unified_diff(old_lines, new_lines, lineterm="", n=1)
        if ln.startswith("-") and not ln.startswith("---")
    ]
    added = [
        ln[1:]
        for ln in difflib.unified_diff(old_lines, new_lines, lineterm="", n=1)
        if ln.startswith("+") and not ln.startswith("+++")
    ]
    return (removed[0] if removed else rel_line), (added[0] if added else "")


def main() -> int:
    if not CACHE.is_file():
        print("missing .mutmut-cache; run: python3 -m mutmut run", file=sys.stderr)
        return 1
    source = (ROOT / TARGET).read_text(encoding="utf-8")
    ranges = function_ranges(source)

    conn = sqlite3.connect(f"file:{CACHE}?mode=ro", uri=True)
    rows = conn.execute(
        "SELECT m.id, s.filename, l.line_number, l.line, m.\"index\", m.status "
        "FROM Mutant m JOIN Line l ON m.line = l.id "
        "JOIN SourceFile s ON l.sourcefile = s.id ORDER BY m.id"
    ).fetchall()
    conn.close()

    mutants: list[dict] = []
    for pk, filename, line_number, rel_line, index, raw_status in rows:
        status = STATUS_MAP.get(raw_status, raw_status)
        original_line, mutated_line = compute_mutation_diff(
            source, rel_line, int(index), int(line_number)
        )
        operator = classify(original_line, mutated_line)
        mutants.append(
            {
                "id": f"{filename.replace('/', '.')}.{enclosing_function(ranges, int(line_number))}__mutmut_{pk}",
                "pk": int(pk),
                "location": f"{filename}:{line_number}",
                "function": enclosing_function(ranges, int(line_number)),
                "operator": operator,
                "status": status,
                "original": original_line.strip(),
                "mutated": mutated_line.strip(),
            }
        )

    killed = sum(1 for m in mutants if m["status"] == "killed")
    survived = sum(1 for m in mutants if m["status"] == "survived")
    other = len(mutants) - killed - survived

    data = {
        "tool": "mutmut 2.5.1",
        "target": TARGET,
        "command": (
            "python3 -B -m mutmut run --no-progress --CI  "
            "# [tool.mutmut] paths_to_mutate=solution/migrate_and_backfill.py "
            "runner='bash scripts/run_mutation_tests.sh'"
        ),
        "threshold": THRESHOLD,
        "total": len(mutants),
        "killed": killed,
        "survived": survived,
        "other": other,
        "mutants": mutants,
    }
    RESULTS_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    by_operator: dict[str, Counter] = defaultdict(Counter)
    for m in mutants:
        by_operator[m["operator"]][m["status"]] += 1

    lines = [
        "# 变异测试报告（mutmut 2.5.1）",
        "",
        f"- 目标：`{TARGET}`",
        f"- 命令：`{data['command']}`",
        f"- 判定阈值：存活数 <= {THRESHOLD} 判通过",
        f"- 结果：total={len(mutants)}, killed={killed}, survived={survived}, other={other}",
        f"- 结论：**{'通过' if survived <= THRESHOLD and other == 0 else '不通过'}**"
        f"（存活 {survived} / 阈值 {THRESHOLD}）",
        "",
        "## 按变异算子汇总",
        "",
        "| 变异算子 | 被杀 | 存活 |",
        "| --- | --- | --- |",
    ]
    for operator in sorted(by_operator):
        counts = by_operator[operator]
        lines.append(f"| {operator} | {counts['killed']} | {counts['survived']} |")
    lines.append(f"| **合计** | **{killed}** | **{survived}** |")
    lines += [
        "",
        "## 逐条结果",
        "",
        "| 变异编号 | 位置 | 变异算子 | 原始行 → 变异行 | 结果 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for m in mutants:
        orig = m["original"].replace("|", "\\|")
        mut = m["mutated"].replace("|", "\\|")
        lines.append(
            f"| `{m['id']}` | `{m['location']}` | {m['operator']} | "
            f"`{orig}` → `{mut}` | {m['status']} |"
        )
    lines.append("")
    REPORT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {RESULTS_JSON.relative_to(ROOT)} and {REPORT_MD.relative_to(ROOT)}")
    print(f"total={len(mutants)} killed={killed} survived={survived} other={other}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
