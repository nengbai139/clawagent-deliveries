#!/usr/bin/env python3
"""执行保留与删除清理任务（到期删除 / 匿名化 + 留痕）。

用法：APP_DATABASE_URL=... python scripts/run_cleanup.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.db import build_engine, build_session_factory  # noqa: E402
from app.security.retention import run_cleanup  # noqa: E402


def main() -> int:
    url = os.getenv("APP_DATABASE_URL", "sqlite+pysqlite:///:memory:")
    engine = build_engine(url)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        stats = run_cleanup(session)
    print(stats)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
