#!/usr/bin/env python3
"""Machine check for rubric/rubric.md structure.

Verifies: four required dimensions, numeric weights summing to 100, per-criterion
yes/no columns and points summing to the dimension weight, and >=5 Blocking
Criteria rows. Exits 0 when valid, 1 otherwise.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

RUBRIC_PATH = Path(__file__).resolve().parent / "rubric.md"
REQUIRED_DIMENSIONS = ("代码质量", "测试质量", "修改范围", "代码规范")
DIMENSION_HEADING_RE = re.compile(
    r"^###\s+\d+\.\d+\s+(.+?)（权重\s*(\d+)）\s*$"
)
SUMMARY_HEADING_RE = re.compile(r"^##\s+\d+\.\s+评分总表")
SECTION_HEADING_RE = re.compile(r"^##\s+")


def _table_rows(lines: list[str]) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("|") or not stripped.endswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if all(set(cell) <= set("-: ") and cell for cell in cells):
            continue
        rows.append(cells)
    return rows


def _split_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current = "preamble"
    sections[current] = []
    for line in text.splitlines():
        heading = DIMENSION_HEADING_RE.match(line)
        if heading:
            current = heading.group(1).strip()
            sections[current] = [line]
        elif SECTION_HEADING_RE.match(line):
            current = line.strip()
            sections[current] = [line]
        else:
            sections.setdefault(current, []).append(line)
    return sections


def validate_rubric_structure(rubric_path: Path = RUBRIC_PATH) -> dict:
    errors: list[str] = []
    if not rubric_path.exists():
        return {"ok": False, "errors": [f"missing rubric file: {rubric_path}"]}
    text = rubric_path.read_text(encoding="utf-8")
    sections = _split_sections(text)
    dimensions: dict[str, dict] = {}

    # 1) Summary table
    summary_lines: list[str] = []
    for key, lines in sections.items():
        if key.startswith("## ") and "评分总表" in key:
            summary_lines = lines
            break
    if not summary_lines:
        errors.append("missing summary table heading '评分总表'")
        summary: dict[str, int] = {}
    else:
        rows = _table_rows(summary_lines)
        if len(rows) < 2:
            errors.append("summary table has no data rows")
            summary = {}
        else:
            header, data_rows = rows[0], rows[1:]
            if len(header) < 4:
                errors.append(f"summary table needs 4 columns, got {len(header)}")
            summary = {}
            for row in data_rows:
                if len(row) < 2:
                    errors.append(f"malformed summary row: {row}")
                    continue
                name = row[0]
                if name not in REQUIRED_DIMENSIONS:
                    errors.append(f"unknown dimension in summary: {name}")
                try:
                    weight = int(row[1])
                except ValueError:
                    errors.append(f"non-integer weight for {name}: {row[1]!r}")
                    continue
                summary[name] = weight
        for required in REQUIRED_DIMENSIONS:
            if required not in summary:
                errors.append(f"summary missing dimension: {required}")
        if summary and sum(summary.values()) != 100:
            errors.append(
                f"dimension weights must sum to 100, got {sum(summary.values())}"
            )

    # 2) Per-dimension criterion tables (### 2.x Name（权重 N）)
    for key, lines in sections.items():
        heading = DIMENSION_HEADING_RE.match(lines[0]) if lines else None
        if not heading:
            continue
        name = heading.group(1).strip()
        weight = int(heading.group(2))
        rows = _table_rows(lines[1:])
        if len(rows) < 2:
            errors.append(f"dimension {name} has no criterion rows")
            continue
        header = rows[0]
        if len(header) < 5:
            errors.append(f"dimension {name} table needs 5 columns, got {len(header)}")
            continue
        if "是" not in header[1] or "否" not in header[2]:
            errors.append(f"dimension {name} header must label 是判据 and 否判据")
        criteria: list[dict] = []
        point_sum = 0
        for row in rows[1:]:
            if len(row) < 5:
                errors.append(f"dimension {name} malformed row: {row}")
                continue
            criterion_id, yes_text, no_text, method, points_raw = row[:5]
            if not criterion_id:
                errors.append(f"dimension {name} row missing id")
            if not yes_text or not no_text or not method:
                errors.append(f"criterion {criterion_id} missing yes/no/method text")
            try:
                points = int(points_raw)
            except ValueError:
                errors.append(f"criterion {criterion_id} points not int: {points_raw!r}")
                continue
            point_sum += points
            criteria.append(
                {
                    "id": criterion_id,
                    "yes": yes_text,
                    "no": no_text,
                    "method": method,
                    "points": points,
                }
            )
        if point_sum != weight:
            errors.append(
                f"dimension {name} points sum {point_sum} != weight {weight}"
            )
        if name in summary and summary[name] != weight:
            errors.append(
                f"dimension {name} heading weight {weight} != summary {summary[name]}"
            )
        dimensions[name] = {
            "weight": weight,
            "points_sum": point_sum,
            "criteria": criteria,
        }
        if name not in REQUIRED_DIMENSIONS:
            errors.append(f"unexpected dimension heading: {name}")

    for required in REQUIRED_DIMENSIONS:
        if required not in dimensions:
            errors.append(f"missing dimension section: {required}")

    # 3) Blocking criteria
    blocking_lines: list[str] = []
    for key, lines in sections.items():
        if "Blocking Criteria" in key:
            blocking_lines = lines
            break
    blocking: list[dict] = []
    if not blocking_lines:
        errors.append("missing '## ... Blocking Criteria' section")
    else:
        rows = _table_rows(blocking_lines)
        if len(rows) < 2:
            errors.append("Blocking Criteria table has no rows")
        else:
            for row in rows[1:]:
                if len(row) < 3:
                    errors.append(f"malformed blocking row: {row}")
                    continue
                blocking.append(
                    {"id": row[0], "condition": row[1], "method": row[2]}
                )
        if len(blocking) < 5:
            errors.append(f"need >=5 blocking criteria, got {len(blocking)}")
        if not any(item["id"].startswith("B") for item in blocking):
            errors.append("blocking criteria ids must start with 'B'")

    return {
        "ok": not errors,
        "errors": errors,
        "dimensions": dimensions,
        "blocking_criteria": blocking,
        "total_weight": sum(item["weight"] for item in dimensions.values()),
    }


def main() -> int:
    result = validate_rubric_structure()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
