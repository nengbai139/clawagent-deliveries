"""验收标准 3：变异测试结果存在、结构完整、得分达标、存活项有合理性说明。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_mutant_report_exists() -> None:
    report_path = ROOT / "grader/mutants/report.json"
    assert report_path.is_file(), "grader/mutants/report.json missing"
    report = json.loads(report_path.read_text(encoding="utf-8"))

    assert report["tool"].startswith("grader/mutants/run_mutants.py")
    assert report["backend"] == "sqlite"
    checkpoint = datetime.fromisoformat(report["generated_at"].replace("Z", "+00:00"))
    assert checkpoint.year >= 2026
    assert report["threshold"] == 0.85
    assert report["total"] == len(report["mutants"]) >= 15
    assert report["killed"] + report["survived"] == report["total"]
    assert report["killed"] > 0
    expected_score = round(report["killed"] / report["total"], 4)
    assert report["score"] == expected_score
    assert report["score"] >= report["threshold"], (
        f"mutation score {report['score']} below threshold {report['threshold']}"
    )
    assert report["survived"] <= int(report["total"] * (1 - report["threshold"]))
    assert report["duration_seconds"] > 0

    harness_source = (ROOT / "grader/mutants/run_mutants.py").read_text(encoding="utf-8")
    seen_ids: set[str] = set()
    operators: set[str] = set()
    for item in report["mutants"]:
        assert item["id"] not in seen_ids, f"duplicate mutant id {item['id']}"
        seen_ids.add(item["id"])
        assert item["id"] in harness_source, f"mutant {item['id']} not defined in run_mutants.py"
        assert (ROOT / "reference" / item["file"]).is_file(), item["file"]
        assert item["status"] in ("killed", "survived")
        assert item["description"].strip()
        assert item["duration_seconds"] >= 0
        operators.add(item["operator"])
        if item["status"] == "killed":
            assert item["killed_by"], f"killed mutant {item['id']} must name failing checks"
        else:
            assert item.get("rationale", "").strip(), (
                f"surviving mutant {item['id']} must explain why it is equivalent/acceptable"
            )

    # 变异既有 Python 业务代码也有 SQL 迁移，覆盖面不是单一文件
    mutated_files = {item["file"] for item in report["mutants"]}
    assert any(path.endswith(".py") for path in mutated_files)
    assert any(path.endswith(".sql") for path in mutated_files)
    assert len(mutated_files) >= 4
    assert {"constant-replace", "condition-replace", "sql-constraint-remove"} <= operators

    readme = ROOT / "grader/mutants/README.md"
    assert readme.is_file() and "mutmut" in readme.read_text(encoding="utf-8")
