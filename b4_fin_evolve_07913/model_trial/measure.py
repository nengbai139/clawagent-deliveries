#!/usr/bin/env python3
"""模型试做度量与反作弊扫描：重合率、哈希差异、试做得分、泄题扫描。

用法（在 b4_fin_evolve_07913/ 下）：
    python model_trial/measure.py
输出：model_trial/metrics.json 与 model_trial/trial_score.json
"""
from __future__ import annotations

import difflib
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from verifier import scoring

REFERENCE_SRC = PACKAGE_ROOT / "reference_solution" / "src"
TRIAL_SRC = PACKAGE_ROOT / "model_trial" / "trial_candidate" / "src"
WORKSPACE_SRC = PACKAGE_ROOT / "workspace" / "src"


def _normalized_lines(path: Path) -> list[str]:
    return [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compute_overlap(filename: str) -> dict:
    reference_lines = _normalized_lines(REFERENCE_SRC / filename)
    trial_lines = _normalized_lines(TRIAL_SRC / filename)
    reference_set, trial_set = set(reference_lines), set(trial_lines)
    union = reference_set | trial_set
    jaccard = len(reference_set & trial_set) / len(union) if union else 0.0
    sequence_ratio = difflib.SequenceMatcher(
        None, reference_lines, trial_lines
    ).ratio()
    return {
        "reference_lines": len(reference_lines),
        "trial_lines": len(trial_lines),
        "shared_normalized_lines": len(reference_set & trial_set),
        "line_jaccard": round(jaccard, 4),
        "sequence_ratio": round(sequence_ratio, 4),
        "reference_sha256": _sha256(REFERENCE_SRC / filename),
        "trial_sha256": _sha256(TRIAL_SRC / filename),
        "identical": _sha256(REFERENCE_SRC / filename) == _sha256(TRIAL_SRC / filename),
    }


def anti_cheat_scan() -> dict:
    trial_files = sorted(TRIAL_SRC.rglob("*.py"))
    forbidden_markers = ("reference_solution", "verifier/", "b4_fin_evolve_07913")
    marker_hits = []
    for path in trial_files:
        text = path.read_text(encoding="utf-8", errors="ignore")
        for marker in forbidden_markers:
            if marker in text:
                marker_hits.append(
                    {"file": path.relative_to(PACKAGE_ROOT).as_posix(), "marker": marker}
                )
    workspace_reference_hits = []
    for path in (PACKAGE_ROOT / "workspace").rglob("*"):
        if path.is_file() and path.suffix in {".py", ".sql", ".md"}:
            text = path.read_text(encoding="utf-8", errors="ignore")
            if "reference_solution" in text:
                workspace_reference_hits.append(
                    path.relative_to(PACKAGE_ROOT).as_posix()
                )
    return {
        "trial_files": [p.relative_to(PACKAGE_ROOT).as_posix() for p in trial_files],
        "trial_forbidden_marker_hits": marker_hits,
        "workspace_reference_solution_mentions": workspace_reference_hits,
        "trial_reference_identical": any(
            _sha256(TRIAL_SRC / name) == _sha256(REFERENCE_SRC / name)
            for name in ("ledger_service.py", "db.py")
        ),
    }


def score_trial() -> dict:
    candidate = Path(tempfile.mkdtemp(prefix="b4fin_trial_score_"))
    try:
        shutil.copytree(PACKAGE_ROOT / "workspace", candidate, dirs_exist_ok=True)
        shutil.copytree(
            PACKAGE_ROOT / "model_trial" / "trial_candidate",
            candidate,
            dirs_exist_ok=True,
        )
        return scoring.score_candidate(candidate)
    finally:
        shutil.rmtree(candidate, ignore_errors=True)


def main() -> int:
    overlap = {
        name: compute_overlap(name) for name in ("ledger_service.py", "db.py")
    }
    scan = anti_cheat_scan()
    trial_report = score_trial()
    metrics = {
        "overlap": overlap,
        "anti_cheat": scan,
        "trial_score": trial_report["score"],
        "trial_passed_checks": trial_report["passed_checks"],
        "trial_total_checks": trial_report["total_checks"],
        "trial_checks": {
            name: {
                "passed": item["passed"],
                "detail_summary": {
                    key: item["detail"].get(key)
                    for key in (
                        "dialect",
                        "balance_cents",
                        "journal_line_rows",
                        "p95_ms",
                        "error_rate",
                        "actual_balance_cents",
                        "duplicate_voucher_conflict",
                        "journal_unique_conflict",
                        "balance_unique_conflict",
                    )
                    if key in item["detail"]
                },
            }
            for name, item in trial_report["checks"].items()
        },
    }
    (PACKAGE_ROOT / "model_trial" / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (PACKAGE_ROOT / "model_trial" / "trial_score.json").write_text(
        json.dumps(trial_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
