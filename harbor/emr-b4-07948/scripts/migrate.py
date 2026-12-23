"""迁移入口：reset / up <step> / down <step>。"""

from __future__ import annotations

import argparse

from psycopg import conninfo

import config
import db


def main() -> None:
    parser = argparse.ArgumentParser(description="执行 EMR 数据库迁移")
    parser.add_argument("command", choices=["reset", "up", "down"])
    parser.add_argument("step", nargs="?", help="001 | 002 | 003")
    parser.add_argument("--dsn", default=None)
    args = parser.parse_args()

    if args.command == "reset":
        target = db.reset_database(args.dsn)
        info = conninfo.conninfo_to_dict(target)
        print("database reset:", info.get("dbname"))
        return
    if not args.step:
        parser.error("up/down 需要 step（001 | 002 | 003）")
    direction = args.command
    path = db.resolve_migration(args.step, direction)
    statements = db.run_migration(args.step, direction, args.dsn)
    rel = path.relative_to(config.HARBOR_ROOT)
    print(f"{direction} {rel}: {statements} statements executed")


if __name__ == "__main__":
    main()
