"""Acceptance criterion 6: source and license declaration completeness."""
from __future__ import annotations

from pathlib import Path

from tests import dbutil

ROOT = dbutil.ROOT
DOC = ROOT / "LICENSE.sources.md"
IGNORED_DIRS = {"__pycache__", ".pytest_cache", ".mutmut", "mutants"}
IGNORED_SUFFIXES = {".db", ".sqlite3", ".pyc", ".pyo"}


def _tables():
    lines = DOC.read_text(encoding="utf-8").splitlines()
    tables = []
    current = []
    for line in lines:
        if line.strip().startswith("|") and line.strip().endswith("|"):
            current.append([cell.strip() for cell in line.strip().strip("|").split("|")])
        else:
            if current:
                tables.append(current)
                current = []
    if current:
        tables.append(current)
    return tables


def _parse_table(table):
    assert len(table) >= 2
    header = table[0]
    assert "---" in table[1][0]
    rows = []
    for row in table[2:]:
        assert len(row) == len(header), f"bad row: {row}"
        rows.append(dict(zip(header, row)))
    return header, rows


def test_license_sources_covers_all_delivered_files():
    text = DOC.read_text(encoding="utf-8")
    for keyword in ("来源", "许可证", "允许训练", "允许改写"):
        assert keyword in text

    delivered_rows = []
    tool_rows = []
    for table in _tables():
        header, rows = _parse_table(table)
        if {"交付物", "来源", "许可证", "允许训练", "允许改写"} <= set(header):
            delivered_rows.extend(rows)
        elif {"工具/依赖", "来源", "许可证", "允许训练", "允许改写"} <= set(header):
            tool_rows.extend(rows)

    assert delivered_rows, "LICENSE.sources.md missing 交付物 table"
    assert tool_rows, "LICENSE.sources.md missing 工具/依赖 table"

    for row in delivered_rows + tool_rows:
        assert row["来源"], f"empty source: {row}"
        assert row["许可证"], f"empty license: {row}"
        assert row["允许训练"] == "是", f"training not allowed: {row}"
        assert row["允许改写"] == "是", f"rewrite not allowed: {row}"

    keys = [row["交付物"].strip("`") for row in delivered_rows]
    for key in keys:
        assert (ROOT / key.rstrip("/")).exists(), f"declared path does not exist: {key}"

    # Every delivered file (excluding caches) must be covered by an exact row
    # or a directory row ending with '/'.
    missing = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        if path.suffix in IGNORED_SUFFIXES:
            continue
        rel = path.relative_to(ROOT).as_posix()
        covered = any(
            rel == key or (key.endswith("/") and rel.startswith(key))
            for key in keys
        )
        if not covered:
            missing.append(rel)
    assert not missing, f"files not covered by LICENSE.sources.md: {missing}"

    tools = " ".join(row["工具/依赖"] for row in tool_rows).lower()
    for tool in ("python", "sqlite", "pytest", "mutmut"):
        assert tool in tools, f"external tool not declared: {tool}"
