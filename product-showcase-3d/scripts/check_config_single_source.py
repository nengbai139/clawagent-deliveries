#!/usr/bin/env python3
"""Config single-source scanner (stdlib only, AST-equivalent lexical scan).

Proves that business thresholds / tunables live only in solution/config.js:
  1. solution/main.js and solution/logic.js contain no numeric literals outside {0, 1, 2}
     (comments, strings and template literals are stripped first);
  2. solution/main.js imports './config.js';
  3. solution/style.css does not hardcode the compact breakpoint (720);
  4. prints the tunables found in solution/config.js.

Usage: python3 scripts/check_config_single_source.py
Exit code 0 iff all checks pass.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
SOLUTION = PACKAGE_ROOT / "solution"
ALLOWED_NUMBERS = {0.0, 1.0, 2.0}

TUNABLE_PATTERNS = {
    "compactBreakpointPx": r"compactBreakpointPx:\s*([0-9.]+)",
    "wrapAtDeg": r"wrapAtDeg:\s*([0-9.]+)",
    "zoomMin": r"zoom:\s*\{[^}]*?min:\s*([0-9.]+)",
    "zoomMax": r"zoom:\s*\{[^}]*?max:\s*([0-9.]+)",
    "grindMin": r"grind:\s*\{[^}]*?min:\s*([0-9.]+)",
    "grindMax": r"grind:\s*\{[^}]*?max:\s*([0-9.]+)",
    "frameSampleCount": r"frameSampleCount:\s*([0-9.]+)",
    "p95Rank": r"p95Rank:\s*([0-9.]+)",
    "dragSampleCount": r"dragSampleCount:\s*([0-9.]+)",
    "rotateLatencyMedianBudgetMs": r"rotateLatencyMedianBudgetMs:\s*([0-9.]+)",
    "frameP95BudgetMs": r"frameP95BudgetMs:\s*([0-9.]+)",
    "errorRateBudget": r"errorRateBudget:\s*([0-9.]+)",
    "maxFrameIntervalMs": r"maxFrameIntervalMs:\s*([0-9.]+)",
}


def strip_comments_strings_and_templates(source: str) -> str:
    """Replace comments / strings / template literals with spaces, keep newlines."""
    out: list[str] = []
    i = 0
    n = len(source)
    state = "normal"
    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if state == "normal":
            if ch == "/" and nxt == "/":
                state = "line_comment"
                out.append("  ")
                i += 2
                continue
            if ch == "/" and nxt == "*":
                state = "block_comment"
                out.append("  ")
                i += 2
                continue
            if ch == "'":
                state = "single"
                out.append(" ")
                i += 1
                continue
            if ch == '"':
                state = "double"
                out.append(" ")
                i += 1
                continue
            if ch == "`":
                state = "template"
                out.append(" ")
                i += 1
                continue
            out.append(ch)
            i += 1
        elif state == "line_comment":
            if ch == "\n":
                state = "normal"
                out.append("\n")
            else:
                out.append(" ")
            i += 1
        elif state == "block_comment":
            if ch == "*" and nxt == "/":
                state = "normal"
                out.append("  ")
                i += 2
                continue
            out.append("\n" if ch == "\n" else " ")
            i += 1
        elif state in {"single", "double", "template"}:
            quote = "'" if state == "single" else ('"' if state == "double" else "`")
            if ch == "\\" and i + 1 < n:
                out.append("  ")
                i += 2
                continue
            if ch == quote:
                state = "normal"
                out.append(" ")
                i += 1
                continue
            out.append("\n" if ch == "\n" else " ")
            i += 1
    return "".join(out)


NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_$])(\d+(?:\.\d+)?|\.\d+)")


def find_numeric_literals(source: str) -> tuple[int, list[float]]:
    stripped = strip_comments_strings_and_templates(source)
    values: list[float] = []
    for match in NUMBER_RE.finditer(stripped):
        raw = match.group(1)
        value = float(raw)
        values.append(value)
    offenders = [v for v in values if v not in ALLOWED_NUMBERS]
    return len(values), offenders


def check() -> int:
    failures: list[str] = []
    for name in ("main.js", "logic.js"):
        path = SOLUTION / name
        count, offenders = find_numeric_literals(path.read_text(encoding="utf-8"))
        print(
            f"[scan] solution/{name}: {count} numeric literals, "
            f"outside [0.0, 1.0, 2.0]: {sorted(set(offenders))}"
        )
        if offenders:
            failures.append(f"solution/{name} has hardcoded numeric literals outside [0,1,2]: {sorted(set(offenders))}")

    main_source = (SOLUTION / "main.js").read_text(encoding="utf-8")
    imports_config = re.search(r"from\s+['\"]\./config\.js['\"]", main_source) is not None
    print(f"[scan] solution/main.js imports './config.js': {'yes' if imports_config else 'no'}")
    if not imports_config:
        failures.append("solution/main.js does not import ./config.js")

    logic_source = (SOLUTION / "logic.js").read_text(encoding="utf-8")
    imports_config_logic = re.search(r"from\s+['\"]\./config\.js['\"]", logic_source) is not None
    print(
        "[scan] solution/logic.js imports './config.js': "
        f"{'yes' if imports_config_logic else 'no (receives config via arguments)'}"
    )

    css = (SOLUTION / "styles.css").read_text(encoding="utf-8")
    css_no_comments = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    hardcoded_breakpoint = re.search(r"(?<![0-9])720(?![0-9])", css_no_comments) is not None
    print(
        f"[scan] solution/style.css hardcoded 720: "
        f"{'YES' if hardcoded_breakpoint else 'no (compact via body.is-compact)'}"
    )
    if hardcoded_breakpoint:
        failures.append("solution/style.css hardcodes the 720 breakpoint")

    config_source = (SOLUTION / "config.js").read_text(encoding="utf-8")
    tunables: dict[str, str] = {}
    for key, pattern in TUNABLE_PATTERNS.items():
        match = re.search(pattern, config_source, flags=re.S)
        if not match:
            failures.append(f"config.js missing tunable: {key}")
            continue
        tunables[key] = match.group(1)
    print(f"[scan] solution/config.js tunables: {json.dumps(tunables)}")

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}", file=sys.stderr)
        return 1
    print("OK: config is single source of truth")
    return 0


if __name__ == "__main__":
    raise SystemExit(check())
