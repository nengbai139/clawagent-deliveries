"""取证脚本：打印空提交 → 迁移 → 回填 → 判分 → down 的原始输出。

用法：
    python3 scripts/show_pipeline_flow.py              # 默认：无 DSN 时走 mock_pg
    PIPELINE_BACKEND=postgres PIPELINE_DSN=postgresql://pipeline:pipeline@127.0.0.1:55432/pipeline_test \
        python3 scripts/show_pipeline_flow.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from grading.grader import grade  # noqa: E402
from solution import empty_submission  # noqa: E402
from solution import migrate_and_backfill as pipeline  # noqa: E402
from solution.config import PipelineSettings  # noqa: E402
from solution.db import connect  # noqa: E402


def reset(db) -> None:
    db.rollback()
    db.execute_script(
        "DROP TABLE IF EXISTS billing_runs;"
        "DROP TABLE IF EXISTS usage_events;"
        "DROP TABLE IF EXISTS plans;"
        "DROP TABLE IF EXISTS users;"
        "DROP TABLE IF EXISTS tenants;"
    )
    db.commit()


def main() -> int:
    settings = PipelineSettings.from_env()
    db = connect(settings)
    try:
        reset(db)
        print(f"backend: {db.backend_name}")
        print("### ① 空提交（SELECT 1）")
        empty = empty_submission.run(settings, db=db)
        empty_grade = grade(db, tolerance=settings.amount_tolerance)
        print(f"statements: {empty['statements']}")
        print(f"tables_after: {empty['tables_after']}")
        print(f"grade.passed: {empty_grade.passed}")

        reset(db)
        print("### ② 空库迁移")
        tables = pipeline.migrate_up(db, settings)
        print(f"migrate: {tables} tables created")
        print(f"table_names: {db.list_tables()}")
        print(f"billing_runs_rows: {db.count_rows('billing_runs')}")

        print("### ③ 回填默认种子（fixtures/usage_events.json）")
        seed = pipeline.load_seed(settings.seed_path)
        first = pipeline.backfill(db, seed, settings)
        print(
            f"backfill: {first['inserted']} rows inserted, "
            f"{first['duplicates_skipped']} duplicates skipped, {first['errors']} errors"
        )
        print(f"batches: {first['batches']} billing_runs: {first['billing_runs']}")
        print(f"usage_events_rows: {db.count_rows('usage_events')}")

        print("### ④ 重复回填（幂等）")
        second = pipeline.backfill(db, seed, settings)
        print(
            f"backfill: {second['inserted']} rows inserted, "
            f"{second['duplicates_skipped']} duplicates skipped, {second['errors']} errors"
        )
        print(f"usage_events_rows: {db.count_rows('usage_events')}")
        print(f"billing_runs_rows: {db.count_rows('billing_runs')}")

        print("### ⑤ 判分")
        result = grade(db, tolerance=settings.amount_tolerance)
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))

        print("### ⑥ down 后空库")
        remaining = pipeline.migrate_down(db, settings)
        print(f"tables_after_down: {remaining} {db.list_tables()}")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
