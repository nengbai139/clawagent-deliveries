#!/usr/bin/env python3
"""静态扫描：确认断点常量只存在于唯一配置载体，不在页面里硬编码。

用 Dart 词法级扫描（剥离注释与字符串后匹配独立数字 token）代替人工 grep，
输出可复核的计数与逐文件结果。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CONFIG_REL = Path("lib/config/layout_config.dart")
MAGIC_VALUES = {"600", "1200"}
REQUIRED_REFS = {
    "reference": (
        "lib/pages/session_list_page.dart",
        ("LayoutConfig.singleColumnMaxWidth", "LayoutConfig.twoColumnMaxWidth"),
    ),
    "alternatives/alt_correct": (
        "lib/pages/session_list_page.dart",
        ("LayoutConfig.singleColumnMaxWidth", "LayoutConfig.twoColumnMaxWidth"),
    ),
}
SCAN_ROOTS = [
    "flutter_workspace",
    "reference",
    "alternatives/alt_correct",
    "defects/fixed_return",
    "defects/bad_breakpoints",
    "defects/drop_invalid",
    "defects/no_safe_area",
]


def strip_dart_comments_and_strings(source: str) -> str:
    """把 Dart 源码中的注释和字符串替换为空格，保留换行与位置。"""
    out: list[str] = []
    i = 0
    n = len(source)
    while i < n:
        c = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if c == "/" and nxt == "/":
            while i < n and source[i] != "\n":
                out.append(" ")
                i += 1
            continue
        if c == "/" and nxt == "*":
            out.append("  ")
            i += 2
            while i < n and not (source[i] == "*" and i + 1 < n and source[i + 1] == "/"):
                out.append("\n" if source[i] == "\n" else " ")
                i += 1
            if i < n:
                out.append("  ")
                i += 2
            continue
        if c in ("'", '"'):
            quote = c
            raw = i > 0 and source[i - 1] == "r"
            triple = source[i : i + 3] == quote * 3
            delim = quote * 3 if triple else quote
            out.append(" " * len(delim))
            i += len(delim)
            while i < n:
                if not raw and source[i] == "\\" and i + 1 < n:
                    out.append("  ")
                    i += 2
                    continue
                if source[i : i + len(delim)] == delim:
                    out.append(" " * len(delim))
                    i += len(delim)
                    break
                out.append("\n" if source[i] == "\n" else " ")
                i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


NUM_TOKEN = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])")


def scan_root(root: Path) -> tuple[int, int, list[str]]:
    files = sorted((root / "lib").rglob("*.dart"))
    checked = 0
    violations: list[str] = []
    for path in files:
        rel = path.relative_to(root)
        if rel == CONFIG_REL:
            continue
        checked += 1
        cleaned = strip_dart_comments_and_strings(path.read_text(encoding="utf-8"))
        for match in NUM_TOKEN.finditer(cleaned):
            token = match.group(1)
            if token in MAGIC_VALUES or token.rstrip("0").rstrip(".") in MAGIC_VALUES:
                line = cleaned.count("\n", 0, match.start()) + 1
                violations.append(f"{root.name}/{rel.as_posix()}:{line} 出现魔法数字 {token}")
    return checked, len(files), violations


def main() -> int:
    total_files = 0
    total_violations = 0
    for root_name in SCAN_ROOTS:
        root = REPO / root_name
        checked, files, violations = scan_root(root)
        total_files += files
        config = root / CONFIG_REL
        config_ok = config.exists() and "singleColumnMaxWidth = 600" in config.read_text(encoding="utf-8") and "twoColumnMaxWidth = 1200" in config.read_text(encoding="utf-8")
        print(
            f"[dart-scan] {root_name}: files={files} checked_outside_config={checked} "
            f"magic_600_1200={len(violations)} config_carrier_ok={config_ok}"
        )
        total_violations += len(violations)
        for v in violations:
            print(f"  VIOLATION {v}")

    for root_name, (rel_page, refs) in REQUIRED_REFS.items():
        page = REPO / root_name / rel_page
        text = page.read_text(encoding="utf-8")
        present = {ref: (ref in text) for ref in refs}
        ok = all(present.values())
        print(f"[dart-scan] {root_name}/{rel_page}: refs={present} ok={ok}")
        if not ok:
            total_violations += 1

    print(
        f"[dart-scan] scanned={total_files} files, magic_breakpoint_literals_outside_config="
        f"{total_violations}, result={'OK' if total_violations == 0 else 'FAIL'}"
    )
    return 0 if total_violations == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
