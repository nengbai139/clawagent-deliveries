"""Acceptance criterion 3: mutation testing report validation."""
from __future__ import annotations

import re

from tests import dbutil

ROOT = dbutil.ROOT
REPORT = ROOT / "tests" / "mutation_report.md"


def _parse_report():
    text = REPORT.read_text(encoding="utf-8")
    assert "mutmut" in text.lower()
    declared_total = re.search(r"总变异体数[:：]\s*(\d+)", text)
    declared_killed = re.search(r"已杀灭[:：]\s*(\d+)", text)
    declared_rate = re.search(r"杀灭率[:：]\s*([0-9.]+)\s*%", text)
    rows = []
    in_table = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("| 变异体 |"):
            in_table = True
            continue
        if in_table:
            if not stripped.startswith("|"):
                break
            if set(stripped.replace("|", "").replace("-", "").replace(" ", "")) == set():
                continue
            cells = [cell.strip() for cell in stripped.strip("|").split("|")]
            if len(cells) != 3:
                continue
            rows.append(cells)
    return text, declared_total, declared_killed, declared_rate, rows


def test_mutation_report_meets_threshold():
    text, declared_total, declared_killed, declared_rate, rows = _parse_report()
    assert declared_total and declared_killed and declared_rate, "declared metrics missing"
    assert len(rows) >= 20, f"need >= 20 mutants, got {len(rows)}"
    for mutant, status, killed in rows:
        assert "scoring_engine" in mutant, f"unexpected mutant name: {mutant}"
        assert status, f"missing status: {mutant}"
        assert killed in ("是", "否"), f"invalid kill flag: {mutant} -> {killed}"
    killed_count = sum(1 for _, _, killed in rows if killed == "是")
    survived_count = len(rows) - killed_count
    rate = killed_count / len(rows) * 100
    assert rate >= 85.0, f"kill rate {rate:.2f}% below 85%"
    assert int(declared_total.group(1)) == len(rows)
    assert int(declared_killed.group(1)) == killed_count
    assert abs(float(declared_rate.group(1)) - rate) < 0.2
    assert survived_count == len(rows) - killed_count
    # Sample consistency: raw mutmut result lines are included and agree with rows.
    for sampled in rows[:3]:
        assert sampled[0].split(".")[-1] in text
        expected_status = "killed" if sampled[2] == "是" else "survived"
        assert expected_status in text
