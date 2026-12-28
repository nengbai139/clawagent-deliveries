"""虚构种子数据加载器：先建 schema 再灌入 seed_data.sql。"""
from __future__ import annotations

import pathlib
import sqlite3

HERE = pathlib.Path(__file__).resolve().parent


def init_db(db_path: str, apply_migration: pathlib.Path | None = None) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript((HERE / "schema.sql").read_text(encoding="utf-8"))
        if apply_migration is not None:
            conn.executescript(apply_migration.read_text(encoding="utf-8"))
        conn.executescript((HERE / "seed_data.sql").read_text(encoding="utf-8"))
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    import sys

    target = sys.argv[1] if len(sys.argv) > 1 else "finance.db"
    init_db(target)
    print(f"seeded {target}")