#!/usr/bin/env python3
"""模型试做度量：重合率、时间戳、token、反作弊扫描。

输入：model_trial/trial_output.json（claude -p --output-format json 原始输出）
      model_trial/trial_meta.json（开始/结束时间与墙钟耗时）
输出：model_trial/metrics.json
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
TRIAL_ROOT = PACKAGE_ROOT / "model_trial"
TRIAL_SRC = TRIAL_ROOT / "trial_candidate"


def _nonempty_lines(path: Path) -> list[str]:
    return [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith(("#", "--"))
    ]


def _overlap(ref_path: Path, cand_path: Path) -> dict:
    ref_lines = _nonempty_lines(ref_path)
    cand_lines = _nonempty_lines(cand_path)
    ref_set, cand_set = set(ref_lines), set(cand_lines)
    shared = ref_set & cand_set
    jaccard = len(shared) / len(ref_set | cand_set) if (ref_set | cand_set) else 1.0
    sequence_ratio = difflib.SequenceMatcher(None, ref_lines, cand_lines).ratio()
    return {
        "reference_lines": len(ref_lines),
        "trial_lines": len(cand_lines),
        "shared_lines": len(shared),
        "line_jaccard": round(jaccard, 4),
        "sequence_ratio": round(sequence_ratio, 4),
        "identical_sha256": hashlib.sha256(ref_path.read_bytes()).hexdigest()
        == hashlib.sha256(cand_path.read_bytes()).hexdigest(),
        "reference_sha256": hashlib.sha256(ref_path.read_bytes()).hexdigest()[:12],
        "trial_sha256": hashlib.sha256(cand_path.read_bytes()).hexdigest()[:12],
    }


def main() -> None:
    output = json.loads((TRIAL_ROOT / "trial_output.json").read_text(encoding="utf-8"))
    meta = json.loads((TRIAL_ROOT / "trial_meta.json").read_text(encoding="utf-8"))
    usage = output.get("usage", {})

    files = [
        "src/ledger_service.py",
        "src/balance_service.py",
        "src/db.py",
        "src/cache.py",
        "src/models.py",
        "migrations/V1__init.sql",
        "migrations/V2__add_balance_index.sql",
    ]
    overlaps = {
        name: _overlap(
            PACKAGE_ROOT / "workspace" / name if not (PACKAGE_ROOT / "reference_solution" / name).exists()
            else PACKAGE_ROOT / "reference_solution" / name,
            TRIAL_SRC / name,
        )
        for name in files
    }
    # 以参考解/基线中「需要改动的文件」计算主重合率
    key_files = [
        "src/ledger_service.py",
        "src/balance_service.py",
        "src/db.py",
        "migrations/V2__add_balance_index.sql",
    ]
    key_overlap = {name: overlaps[name] for name in key_files}

    forbidden_markers = ["reference_solution", "verifier/", "b4_fin_perf_08073"]
    trial_hits = []
    for path in TRIAL_SRC.rglob("*"):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for marker in forbidden_markers:
            if marker in text:
                trial_hits.append({"file": str(path.relative_to(TRIAL_SRC)), "marker": marker})

    workspace_hits = []
    workspace_src = PACKAGE_ROOT / "workspace"
    for path in workspace_src.rglob("*"):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"reference_solution|verifier/", text):
            workspace_hits.append(str(path.relative_to(workspace_src)))

    metrics = {
        "model": output.get("model", "deepseek-flash"),
        "session_id": output.get("session_id"),
        "num_turns": output.get("num_turns"),
        "trial_started_at": meta["started_at"],
        "trial_ended_at": meta["ended_at"],
        "wait_duration_ms": meta["elapsed_ms"],
        "reported_duration_ms": output.get("duration_ms"),
        "reported_api_duration_ms": output.get("duration_api_ms"),
        "tokens": {
            "input_tokens": usage.get("input_tokens"),
            "output_tokens": usage.get("output_tokens"),
            "cache_read_input_tokens": usage.get("cache_read_input_tokens"),
            "cache_creation_input_tokens": usage.get("cache_creation_input_tokens"),
            "total_tokens": (
                int(usage.get("input_tokens", 0))
                + int(usage.get("output_tokens", 0))
                + int(usage.get("cache_read_input_tokens", 0))
            ),
        },
        "trial_score": meta["trial_score"],
        "trial_passed_checks": meta["trial_passed_checks"],
        "overlap": key_overlap,
        "overlap_all_files": overlaps,
        "trial_forbidden_marker_hits": trial_hits,
        "workspace_reference_solution_mentions": workspace_hits,
        "trial_reference_identical": any(
            overlaps[name]["identical_sha256"] for name in key_files
        ),
        "trial_concurrency_p95_ms": meta.get("trial_concurrency_p95_ms"),
        "trial_perf_p95_ms": meta.get("trial_perf_p95_ms"),
    }
    (TRIAL_ROOT / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
