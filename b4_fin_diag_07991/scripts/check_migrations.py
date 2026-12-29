"""在全新空库上执行 up -> down -> up 并输出真实迁移日志（参考解迁移链）。"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import psycopg2

B4_ROOT = Path(__file__).resolve().parent.parent
if str(B4_ROOT) not in sys.path:
    sys.path.insert(0, str(B4_ROOT))
if str(B4_ROOT / "workspace") not in sys.path:
    sys.path.insert(0, str(B4_ROOT / "workspace"))

import config  # noqa: E402
from scripts.pg_local import ensure_cluster  # noqa: E402
from verifier.run import create_fresh_database, drop_database, load_module, prepare_workspace  # noqa: E402


def main() -> int:
    ensure_cluster()
    settings = config.load_settings()
    workspace_dir = prepare_workspace("reference")
    dbname, url = create_fresh_database(settings, "miglog")
    conn = None
    try:
        conn = psycopg2.connect(url)
        db_module = load_module(workspace_dir, "db")
        migrations = workspace_dir / "migrations"
        up_first = db_module.apply_migrations(conn, migrations, "up")
        versions_up = db_module.applied_versions(conn)
        tables_up = db_module.business_tables(conn)
        down_all = db_module.apply_migrations(conn, migrations, "down")
        versions_down = db_module.applied_versions(conn)
        tables_down = db_module.business_tables(conn)
        up_second = db_module.apply_migrations(conn, migrations, "up")
        print(
            json.dumps(
                {
                    "fresh_database": dbname,
                    "up_first": up_first,
                    "versions_after_up": versions_up,
                    "tables_after_up": tables_up,
                    "down_all": down_all,
                    "versions_after_down": versions_down,
                    "tables_after_down": tables_down,
                    "up_second": up_second,
                    "ok": up_first == ["V1", "V2", "V3", "V4"]
                    and versions_down == []
                    and tables_down == []
                    and up_second == ["V1", "V2", "V3", "V4"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    finally:
        if conn is not None:
            conn.close()
        drop_database(settings, dbname)
        shutil.rmtree(workspace_dir.parent, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
