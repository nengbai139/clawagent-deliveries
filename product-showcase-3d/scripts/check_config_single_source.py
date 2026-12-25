#!/usr/bin/env python3
"""证明「参数只有一处载体」：除 solution/config.js 外，运行时代码不含业务阈值字面量。

做法（等价于 AST 扫描的轻量词法扫描）：
  1. 剥离 main.js / logic.js 的注释、字符串、模板字符串（保留 ${...} 表达式）；
  2. 提取全部数字字面量，只允许结构性常量 {0, 1, 2}（数组下标、半数、步进、符号）；
  3. 断言 main.js 显式导入 ./config.js、config.js 含 rubric 约定的全部阈值键；
  4. 断言 style.css 不硬编码 768（紧凑断点只经 config.js → body.is-compact 生效）。

退出码 0 = 通过；1 = 发现硬编码。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
SOLUTION = PACKAGE_ROOT / "solution"
ALLOWED_STRUCTURAL = {0.0, 1.0, 2.0}

NUMBER_RE = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])")


def strip_js_literals(src: str) -> str:
    """Remove comments and string/template literal text, keeping ${...} code."""
    out: list[str] = []
    i = 0
    n = len(src)
    while i < n:
        c = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if c == "/" and nxt == "/":
            while i < n and src[i] != "\n":
                i += 1
            continue
        if c == "/" and nxt == "*":
            i += 2
            while i < n and not (src[i] == "*" and i + 1 < n and src[i + 1] == "/"):
                i += 1
            i += 2
            continue
        if c in ('"', "'"):
            quote = c
            i += 1
            while i < n:
                if src[i] == "\\":
                    i += 2
                    continue
                if src[i] == quote:
                    i += 1
                    break
                i += 1
            out.append(" ")
            continue
        if c == "`":
            out.append(" ")
            i += 1
            while i < n:
                if src[i] == "\\":
                    i += 2
                    continue
                if src[i] == "`":
                    i += 1
                    break
                if src[i] == "$" and i + 1 < n and src[i + 1] == "{":
                    depth = 0
                    j = i + 1
                    start = i + 2
                    consumed = False
                    while j < n:
                        if src[j] == "{":
                            depth += 1
                        elif src[j] == "}":
                            depth -= 1
                            if depth == 0:
                                out.append(" ")
                                out.append(strip_js_literals(src[start:j]))
                                out.append(" ")
                                i = j + 1
                                consumed = True
                                break
                        j += 1
                    if not consumed:
                        i = n
                    continue
                i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def numeric_literals(path: Path) -> list[tuple[str, float]]:
    text = path.read_text(encoding="utf-8")
    cleaned = strip_js_literals(text)
    found = []
    for match in NUMBER_RE.finditer(cleaned):
        token = match.group(0)
        found.append((token, abs(float(token))))
    return found


def main() -> int:
    failures: list[str] = []
    files = ["main.js", "logic.js"]
    for name in files:
        path = SOLUTION / name
        lits = numeric_literals(path)
        bad = [(tok, val) for tok, val in lits if val not in ALLOWED_STRUCTURAL]
        print(f"[scan] solution/{name}: {len(lits)} numeric literals, outside {sorted(ALLOWED_STRUCTURAL)}: {bad}")
        if bad:
            failures.append(f"solution/{name} 含非结构性数字字面量: {bad}")

    main_text = (SOLUTION / "main.js").read_text(encoding="utf-8")
    if "from './config.js'" not in main_text:
        failures.append("solution/main.js 未导入 ./config.js")
    else:
        print("[scan] solution/main.js imports './config.js': yes")

    config_text = (SOLUTION / "config.js").read_text(encoding="utf-8")
    required = {
        "compactBreakpointPx": "768",
        "frameSampleCount": "100",
        "p95Rank": "95",
        "dragSampleCount": "5",
        "rotateLatencyMedianBudgetMs": "50",
        "frameP95BudgetMs": "33.4",
        "errorRateBudget": "0.01",
        "maxFrameIntervalMs": "250",
    }
    extracted = {}
    for key, expected in required.items():
        match = re.search(rf"\b{key}\s*:\s*([0-9]+(?:\.[0-9]+)?)", config_text)
        extracted[key] = match.group(1) if match else None
        if extracted[key] != expected:
            failures.append(f"config.js {key} 期望 {expected}，实际 {extracted[key]}")
    print(f"[scan] solution/config.js tunables: {extracted}")

    css = (SOLUTION / "style.css").read_text(encoding="utf-8")
    if "768" in css:
        failures.append("solution/style.css 硬编码了 768（应通过 config.js → body.is-compact）")
    else:
        print("[scan] solution/style.css hardcoded 768: no (compact via body.is-compact)")

    if failures:
        print("FAIL:")
        for item in failures:
            print(f"  - {item}")
        return 1
    print("OK: config is single source of truth")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
