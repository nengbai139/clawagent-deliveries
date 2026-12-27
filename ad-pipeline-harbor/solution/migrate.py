#!/usr/bin/env python3
"""广告投放数据管道 · 参考解迁移脚本（up / down）。

只依赖 Python 标准库 sqlite3；schema 从空库一步建好，down 按依赖逆序删表。
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

SCHEMA_VERSION = "0001_ad_pipeline"
ROOT = Path(__file__).resolve().parent.parent
SEED_ENV = "AD_PIPELINE_SEED_PATH"
DEFAULT_SEED_PATH = ROOT / "environment" / "seed_data.json"

REQUIRED_SEED_KEYS = {
    "advertisers": ("advertiser_id", "name", "created_at"),
    "campaigns": ("campaign_id", "advertiser_id", "name", "channel", "status", "daily_budget_cents"),
    "impressions": ("impression_id", "campaign_id", "event_time", "cost_cents", "clicks", "conversions"),
}

DDL = [
    """
    CREATE TABLE advertisers (
        advertiser_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE campaigns (
        campaign_id TEXT PRIMARY KEY,
        advertiser_id TEXT NOT NULL REFERENCES advertisers(advertiser_id),
        name TEXT NOT NULL,
        channel TEXT NOT NULL,
        status TEXT NOT NULL,
        daily_budget_cents INTEGER NOT NULL CHECK (daily_budget_cents >= 0)
    )
    """,
    """
    CREATE TABLE impressions (
        row_id INTEGER PRIMARY KEY AUTOINCREMENT,
        impression_id TEXT NOT NULL,
        campaign_id TEXT NOT NULL REFERENCES campaigns(campaign_id),
        event_time TEXT NOT NULL,
        cost_cents INTEGER NOT NULL CHECK (cost_cents >= 0),
        clicks INTEGER NOT NULL DEFAULT 0 CHECK (clicks >= 0),
        conversions INTEGER NOT NULL DEFAULT 0 CHECK (conversions >= 0)
    )
    """,
    "CREATE INDEX idx_impressions_campaign_time ON impressions(campaign_id, event_time)",
    "CREATE INDEX idx_impressions_impression_id ON impressions(impression_id)",
    """
    CREATE TABLE pipeline_runs (
        run_id INTEGER PRIMARY KEY AUTOINCREMENT,
        started_at TEXT NOT NULL,
        finished_at TEXT NOT NULL,
        rounds INTEGER NOT NULL,
        campaign_count INTEGER NOT NULL,
        total_impressions INTEGER NOT NULL,
        total_clicks INTEGER NOT NULL,
        total_conversions INTEGER NOT NULL,
        total_cost_cents INTEGER NOT NULL,
        p95_latency_ms REAL NOT NULL,
        skipped_duplicates INTEGER NOT NULL,
        skipped_missing_fk INTEGER NOT NULL
    )
    """,
    """
    CREATE TABLE pipeline_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id INTEGER NOT NULL REFERENCES pipeline_runs(run_id),
        level TEXT NOT NULL,
        message TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX idx_pipeline_logs_run_id ON pipeline_logs(run_id)",
    """
    CREATE TABLE schema_migrations (
        version TEXT PRIMARY KEY,
        applied_at TEXT NOT NULL
    )
    """,
]

DROP_ORDER = [
    "pipeline_logs",
    "pipeline_runs",
    "impressions",
    "campaigns",
    "advertisers",
    "schema_migrations",
]


class MigrationError(RuntimeError):
    """迁移输入或状态不合法时抛出。"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def resolve_seed_path(seed_path: str | os.PathLike[str] | None = None) -> Path:
    if seed_path is not None:
        return Path(seed_path)
    env_path = os.environ.get(SEED_ENV)
    if env_path:
        return Path(env_path)
    return DEFAULT_SEED_PATH


def load_seed(seed_path: str | os.PathLike[str] | None = None) -> dict[str, Any]:
    path = resolve_seed_path(seed_path)
    if not path.is_file():
        raise MigrationError(f"seed file not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise MigrationError(f"seed file is not valid JSON: {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise MigrationError("seed root must be a JSON object")
    return data


def _require_list(seed: Mapping[str, Any], name: str) -> list[Mapping[str, Any]]:
    rows = seed.get(name)
    if not isinstance(rows, list):
        raise MigrationError(f"seed.{name} must be a list")
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            raise MigrationError(f"seed.{name}[{index}] must be an object")
        for field in REQUIRED_SEED_KEYS[name]:
            if field not in row:
                raise MigrationError(f"seed.{name}[{index}] missing field {field}")
    return rows


def _check_unique(kind: str, rows: Iterable[Mapping[str, Any]], id_field: str) -> None:
    seen: set[str] = set()
    for row in rows:
        value = row.get(id_field)
        if not isinstance(value, str) or not value.strip():
            raise MigrationError(f"{kind}.{id_field} must be a non-empty string")
        if value in seen:
            raise MigrationError(f"duplicate {id_field}: {value}")
        seen.add(value)


def _check_non_negative_int(kind: str, row: Mapping[str, Any], field: str) -> None:
    value = row.get(field)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise MigrationError(f"{kind}.{field} must be a non-negative integer, got {value!r}")


def validate_seed(seed: Mapping[str, Any]) -> dict[str, int]:
    """校验虚构种子数据：主键唯一、外键齐全、数值合法。返回三表行数。"""
    if not isinstance(seed, Mapping):
        raise MigrationError("seed must be a mapping")
    advertisers = _require_list(seed, "advertisers")
    campaigns = _require_list(seed, "campaigns")
    impressions = _require_list(seed, "impressions")

    _check_unique("advertisers", advertisers, "advertiser_id")
    _check_unique("campaigns", campaigns, "campaign_id")
    _check_unique("impressions", impressions, "impression_id")

    advertiser_ids = {row["advertiser_id"] for row in advertisers}
    campaign_ids = {row["campaign_id"] for row in campaigns}

    for index, campaign in enumerate(campaigns):
        _check_non_negative_int(f"campaigns[{index}]", campaign, "daily_budget_cents")
        if campaign["advertiser_id"] not in advertiser_ids:
            raise MigrationError(
                f"missing advertiser_id {campaign['advertiser_id']!r} for campaign {campaign['campaign_id']!r}"
            )

    for index, impression in enumerate(impressions):
        _check_non_negative_int(f"impressions[{index}]", impression, "cost_cents")
        _check_non_negative_int(f"impressions[{index}]", impression, "clicks")
        _check_non_negative_int(f"impressions[{index}]", impression, "conversions")
        if impression["campaign_id"] not in campaign_ids:
            raise MigrationError(
                f"missing campaign_id {impression['campaign_id']!r} for impression {impression['impression_id']!r}"
            )

    return {
        "advertisers": len(advertisers),
        "campaigns": len(campaigns),
        "impressions": len(impressions),
    }


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _tables(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()
    return [row[0] for row in rows]


def _indexes(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()
    return [row[0] for row in rows]


def up(
    db_path: str | os.PathLike[str],
    seed: Mapping[str, Any] | None = None,
    seed_path: str | os.PathLike[str] | None = None,
) -> dict[str, Any]:
    """在空 SQLite 库上建表并写入虚构种子数据；失败则整事务回滚。"""
    payload = seed if seed is not None else load_seed(seed_path)
    counts = validate_seed(payload)

    conn = _connect(Path(db_path))
    in_tx = False
    try:
        conn.execute("BEGIN IMMEDIATE")
        in_tx = True
        existing = _tables(conn)
        if existing:
            raise MigrationError(f"schema already present (tables={existing}); run down first")

        for statement in DDL:
            conn.execute(statement)

        conn.executemany(
            "INSERT INTO advertisers(advertiser_id, name, created_at) VALUES (?, ?, ?)",
            [(r["advertiser_id"], r["name"], r["created_at"]) for r in payload["advertisers"]],
        )
        conn.executemany(
            "INSERT INTO campaigns(campaign_id, advertiser_id, name, channel, status, daily_budget_cents) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [
                (
                    r["campaign_id"],
                    r["advertiser_id"],
                    r["name"],
                    r["channel"],
                    r["status"],
                    r["daily_budget_cents"],
                )
                for r in payload["campaigns"]
            ],
        )
        conn.executemany(
            "INSERT INTO impressions(impression_id, campaign_id, event_time, cost_cents, clicks, conversions) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [
                (
                    r["impression_id"],
                    r["campaign_id"],
                    r["event_time"],
                    r["cost_cents"],
                    r["clicks"],
                    r["conversions"],
                )
                for r in payload["impressions"]
            ],
        )
        conn.execute(
            "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
            (SCHEMA_VERSION, _utc_now()),
        )
        violations = conn.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise MigrationError(f"foreign_key_check failed: {[tuple(v) for v in violations]}")
        conn.execute("COMMIT")
        in_tx = False
    except Exception:
        if in_tx:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()

    verify = sqlite3.connect(str(db_path))
    verify.row_factory = sqlite3.Row
    try:
        row_counts = {
            table: verify.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("advertisers", "campaigns", "impressions")
        }
        indexes = _indexes(verify)
        version_row = verify.execute("SELECT version FROM schema_migrations").fetchone()
    finally:
        verify.close()

    return {
        "status": "up",
        "db": str(db_path),
        "schema_version": version_row[0] if version_row else None,
        "row_counts": row_counts,
        "indexes": indexes,
        "tables": _tables_from_file(db_path),
    }


def _tables_from_file(db_path: str | os.PathLike[str]) -> list[str]:
    conn = sqlite3.connect(str(db_path))
    try:
        return _tables(conn)
    finally:
        conn.close()


def down(db_path: str | os.PathLike[str]) -> dict[str, Any]:
    """按依赖逆序删表；可重复执行。"""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = _connect(path)
    dropped: list[str] = []
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            present = _tables(conn)
            for table in DROP_ORDER:
                if table in present:
                    conn.execute(f"DROP TABLE IF EXISTS {table}")
                    dropped.append(table)
            remaining = _tables(conn)
            if remaining:
                raise MigrationError(f"tables remain after down: {remaining}")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()
    return {"status": "down", "db": str(db_path), "dropped_tables": dropped, "remaining_tables": []}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="广告投放数据管道迁移脚本")
    sub = parser.add_subparsers(dest="command", required=True)
    up_parser = sub.add_parser("up")
    up_parser.add_argument("--db", required=True)
    up_parser.add_argument("--seed")
    down_parser = sub.add_parser("down")
    down_parser.add_argument("--db", required=True)
    args = parser.parse_args(argv)

    try:
        if args.command == "up":
            result = up(args.db, seed_path=args.seed)
        else:
            result = down(args.db)
    except MigrationError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
