"""一键运行空提交与参考解两个基线，并把摘要写入 audit/verification_summary.json。"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

B4_ROOT = Path(__file__).resolve().parent.parent
if str(B4_ROOT) not in sys.path:
    sys.path.insert(0, str(B4_ROOT))
if str(B4_ROOT / "workspace") not in sys.path:
    sys.path.insert(0, str(B4_ROOT / "workspace"))

import config  # noqa: E402
from scripts.pg_local import ensure_cluster  # noqa: E402
from verifier.run import run_baseline  # noqa: E402


def _compact(result: dict) -> dict:
    return {
        "total_score": result["total_score"],
        "max_score": result["max_score"],
        "all_checks_passed": result["all_checks_passed"],
        "timestamp": result["timestamp"],
        "elapsed_ms": result["elapsed_ms"],
        "setup": result["setup"],
        "checks": [
            {
                "name": item["name"],
                "weight": item["weight"],
                "passed": item["passed"],
                "details": item["details"],
            }
            for item in result["checks"]
        ],
    }


def main() -> int:
    ensure_cluster()
    settings = config.load_settings()
    empty = run_baseline("empty")
    reference = run_baseline("reference")
    summary = {
        "timestamp": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "environment": {
            "python": sys.version.split()[0],
            "pg_host": settings.pg_host,
            "pg_port": settings.pg_port,
            "pg_db": settings.pg_db,
        },
        "empty_failed_checks": sum(1 for c in empty["checks"] if not c["passed"]),
        "reference_passed_checks": sum(1 for c in reference["checks"] if c["passed"]),
        "empty": _compact(empty),
        "reference": _compact(reference),
    }
    audit_dir = B4_ROOT / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    (audit_dir / "verification_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "empty_score": empty["total_score"],
                "reference_score": reference["total_score"],
                "empty_failed_checks": summary["empty_failed_checks"],
                "reference_passed_checks": summary["reference_passed_checks"],
                "empty_elapsed_ms": empty["elapsed_ms"],
                "reference_elapsed_ms": reference["elapsed_ms"],
                "ok": empty["total_score"] == 0 and reference["total_score"] == 100,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if empty["total_score"] == 0 and reference["total_score"] == 100 else 1


if __name__ == "__main__":
    raise SystemExit(main())
