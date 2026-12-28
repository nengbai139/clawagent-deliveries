"""空提交样本：只执行 `SELECT 1`，不建表、不写数据。

用于验收标准 2「空提交不通过」：判分器 `grading/grader.py` 必须判为失败。
"""

from __future__ import annotations

from typing import Any

from solution.config import PipelineSettings
from solution.db import connect


def run(settings: PipelineSettings, db: Any | None = None) -> dict[str, Any]:
    own_connection = db is None
    connection = connect(settings) if own_connection else db
    try:
        connection.fetchone("SELECT 1")
        connection.commit()
        return {
            "statements": ["SELECT 1"],
            "tables_after": sorted(connection.list_tables()),
        }
    finally:
        if own_connection:
            connection.close()


def main() -> int:
    result = run(PipelineSettings.from_env())
    print(f"empty submission: executed {result['statements']}, tables={result['tables_after']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
