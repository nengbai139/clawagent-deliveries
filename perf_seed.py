#!/usr/bin/env python3
"""压测数据生成 / 一键重置 / 校验（订单 2961 · S4-PERF-001）。

三个固定入口（与投标方案一致）：

```bash
export PERF_ENVIRONMENT=perf
export PERF_DATABASE_URL='postgresql+psycopg://user:pass@host:5432/perf'

# ① 建表（压测专用 Alembic 链 ⇒ 版本表在 perf schema 里）
python3.11 -m alembic -c alembic_perf.ini upgrade head

# ② 生成（清空专用 schema → 重灌 → 统计）
python3.11 perf_seed.py generate --manifest perf_seed_manifest.json

# ③ 一键重置（恢复同一基线）
python3.11 perf_seed.py reset --manifest perf_seed_manifest.json --confirm-perf-reset

# ④ 校验（重算统计 ⇒ 与 manifest / 快照逐字节比较）
python3.11 perf_seed.py verify --manifest perf_seed_manifest.json --compare /tmp/stats-1.json
```

⚠️ **安全闸门**（清库之前逐条校验，任何一条不过就**拒绝清库**）：

1. `PERF_ENVIRONMENT=perf`（防止在应用环境误清）；
2. `PERF_DATABASE_URL` 显式给出（**不读** `APP_DATABASE_URL` ⇒ 压测库与应用库分离）；
3. `manifest.profile_sha256` == 画像文件的 sha256（画像变了 ⇒ 基线变了 ⇒ 拒绝）；
4. 库里的 Alembic 版本 == `manifest.schema_revision`（表结构版本对不上 ⇒ 拒绝）；
5. 八张表确实在 `perf` schema 里（**只碰压测专用 schema**）；
6. `reset` 还必须带 `--confirm-perf-reset`；
7. 并发重置串行化（PostgreSQL `pg_advisory_xact_lock`）。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402

from app.perf.crm_mock import load_crm_provider  # noqa: E402
from app.perf.generator import PerfDataGenerator  # noqa: E402
from app.perf.profile import load_profile  # noqa: E402
from app.perf.schema import PERF_SCHEMA, TABLE_SPECS  # noqa: E402
from app.perf.stats import (  # noqa: E402
    canonical_sha256,
    canonical_stats,
    collect_stats,
)
from app.perf.writer import BulkWriter, ensure_utc  # noqa: E402

#: 重置确认标志（**故意做成长选项**，避免误敲）
CONFIRM_FLAG = "--confirm-perf-reset"

#: 压测 schema 的 Alembic 版本表（PostgreSQL 在 perf schema，SQLite 在默认 schema）
_VERSION_TABLE = {
    "postgresql": f"{PERF_SCHEMA}.alembic_version",
    "sqlite": "alembic_version",
}

REQUIRED_MANIFEST_KEYS = (
    "manifest_version",
    "seed",
    "as_of_utc",
    "profile_file",
    "profile_sha256",
    "schema",
    "schema_revision",
    "expected_counts",
    "expected_sha256",
)


class GuardError(RuntimeError):
    """清库前的闸门没通过。"""


def die(message: str, code: int = 2) -> None:
    print(f"[perf_seed] 拒绝执行：{message}", file=sys.stderr)
    raise SystemExit(code)


def _load_manifest(path: Path) -> dict[str, Any]:
    if not path.exists():
        die(f"清单文件不存在：{path}")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        die(f"清单文件不是合法 JSON：{path}（{exc}）")
    missing = [k for k in REQUIRED_MANIFEST_KEYS if k not in manifest]
    if missing:
        die(f"清单缺少必填字段：{missing}")
    return manifest


def _database_url() -> str:
    """连接串**只**从 `PERF_DATABASE_URL` 读（故意不读 `APP_DATABASE_URL`）。"""
    url = os.getenv("PERF_DATABASE_URL", "").strip()
    if not url:
        die(
            "缺少环境变量 PERF_DATABASE_URL（压测库连接串；"
            "故意不读 APP_DATABASE_URL ⇒ 压测库与应用库分离）"
        )
    return url


def _build_engine(url: str) -> Engine:
    kwargs: dict[str, Any] = {"future": True, "pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


def _applied_revision(connection) -> str | None:
    """压测链当前版本（读版本表）。"""
    table = _VERSION_TABLE.get(connection.dialect.name, "alembic_version")
    try:
        return connection.exec_driver_sql(f"SELECT version_num FROM {table}").scalar()
    except Exception:
        return None


def _check_tables_in_perf_schema(connection) -> None:
    """八张表必须都在压测专用 schema 里（**只允许**操作它）。"""
    dialect = connection.dialect.name
    names = [s.name for s in TABLE_SPECS]
    if dialect == "postgresql":
        sql = (
            "SELECT table_schema, count(*) FROM information_schema.tables "
            "WHERE table_name = ANY(%s) GROUP BY table_schema"
        )
        rows = connection.exec_driver_sql(sql, (names,)).fetchall()
        found = {schema: cnt for schema, cnt in rows}
        if found.get(PERF_SCHEMA) != len(names):
            die(
                f"压测表不在 {PERF_SCHEMA} schema 里（实际分布：{found}）"
                f"⇒ 请先执行 `alembic -c alembic_perf.ini upgrade head`"
            )
    else:
        existing = {
            r[0]
            for r in connection.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type IN ('table','view')"
            ).fetchall()
        }
        missing = [n for n in names if n not in existing]
        if missing:
            die(
                f"压测表缺失：{missing} ⇒ "
                f"请先执行 `alembic -c alembic_perf.ini upgrade head`"
            )


def _preconditions(
    connection,
    manifest: dict[str, Any],
    profile,
    *,
    require_confirmation: bool,
    confirmed: bool = False,
) -> None:
    """清库前的全部闸门（任何一条不过 ⇒ 拒绝）。"""
    env = os.getenv("PERF_ENVIRONMENT", "").strip()
    if env != "perf":
        die(
            f"PERF_ENVIRONMENT={env!r} ≠ 'perf' ⇒ 拒绝在非压测环境清库"
            f"（导出 PERF_ENVIRONMENT=perf 再试）"
        )
    if require_confirmation and not (confirmed or CONFIRM_FLAG in sys.argv):
        die(f"重置必须显式带上 {CONFIRM_FLAG}（防误触）")
    if profile.sha256 != manifest["profile_sha256"]:
        die(
            f"画像哈希与清单不一致：画像={profile.sha256[:16]}… "
            f"清单={str(manifest['profile_sha256'])[:16]}… "
            f"⇒ 画像改了 ⇒ 基线变了 ⇒ 拒绝清库"
        )
    applied = _applied_revision(connection)
    if applied != manifest["schema_revision"]:
        die(
            f"压测 schema 的 Alembic 版本是 {applied!r}，"
            f"清单要求 {manifest['schema_revision']!r} ⇒ 拒绝清库"
            f"（请先跑 `alembic -c alembic_perf.ini upgrade head`）"
        )
    _check_tables_in_perf_schema(connection)


def _advisory_lock(connection) -> None:
    """并发重置串行化（PostgreSQL 事务级 advisory lock）。"""
    if connection.dialect.name == "postgresql":
        connection.exec_driver_sql(
            "SELECT pg_advisory_xact_lock(hashtext('perf_seed_reset'))"
        )


def _rel(path: Path) -> str:
    """输出里用**仓库相对路径**（不要把构建机的绝对路径写进证据）。"""
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(path)


def _write_stats(path: Path, stats: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(stats, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _generate_into_db(engine: Engine, manifest: dict[str, Any], profile) -> dict[str, Any]:
    """清空 + 重灌 + 统计（**单事务** ⇒ 中途失败整笔回滚，旧数据保留）。"""
    crm = load_crm_provider(seed=profile.seed)
    generator = PerfDataGenerator(profile, crm=crm)
    started = time.perf_counter()
    with engine.connect() as connection:
        with connection.begin():
            ensure_utc(connection)
            _advisory_lock(connection)
            writer = BulkWriter(connection, schema=PERF_SCHEMA)
            writer.truncate_all(TABLE_SPECS)
            result = generator.generate(writer)
            stats = collect_stats(
                writer,
                expected_counts=manifest["expected_counts"],
                pii_hits=result.pii_hits,
                seed=profile.seed,
                profile_sha256=profile.sha256,
                schema_revision=manifest["schema_revision"],
                generated_at=datetime.now(timezone.utc).isoformat(),
                elapsed_seconds=time.perf_counter() - started,
            )
    return stats


def cmd_generate(args: argparse.Namespace) -> int:
    manifest = _load_manifest(args.manifest)
    profile = load_profile(args.profile)
    engine = _build_engine(_database_url())
    with engine.connect() as connection:
        ensure_utc(connection)
        _preconditions(connection, manifest, profile, require_confirmation=False)
    stats = _generate_into_db(engine, manifest, profile)
    _write_stats(args.stats_out, stats)
    print(
        json.dumps(
            {
                "status": "ok" if stats["failed_checks"] == 0 else "failed",
                "command": "generate",
                "generated_tables": len(stats["columns"]),
                "failed_checks": stats["failed_checks"],
                "pii_hit_count": stats["pii_hit_count"],
                "total_rows": stats["total_rows"],
                "dataset_sha256": stats["dataset_sha256"],
                "elapsed_seconds": stats.get("elapsed_seconds"),
                "stats_file": _rel(args.stats_out),
            },
            ensure_ascii=False,
        )
    )
    return 0 if stats["failed_checks"] == 0 else 1


def cmd_reset(args: argparse.Namespace) -> int:
    manifest = _load_manifest(args.manifest)
    profile = load_profile(args.profile)
    engine = _build_engine(_database_url())
    with engine.connect() as connection:
        ensure_utc(connection)
        _preconditions(
            connection,
            manifest,
            profile,
            require_confirmation=True,
            confirmed=bool(getattr(args, "confirm_perf_reset", False)),
        )
    stats = _generate_into_db(engine, manifest, profile)
    _write_stats(args.stats_out, stats)
    print(
        json.dumps(
            {
                "status": "ok" if stats["failed_checks"] == 0 else "failed",
                "command": "reset",
                "reset_tables": len(stats["columns"]),
                "failed_checks": stats["failed_checks"],
                "pii_hit_count": stats["pii_hit_count"],
                "total_rows": stats["total_rows"],
                "dataset_sha256": stats["dataset_sha256"],
                "elapsed_seconds": stats.get("elapsed_seconds"),
                "stats_file": _rel(args.stats_out),
            },
            ensure_ascii=False,
        )
    )
    return 0 if stats["failed_checks"] == 0 else 1


def cmd_verify(args: argparse.Namespace) -> int:
    """重算统计 ⇒ 与清单基线 / 快照逐字节比较（只读，不清库）。"""
    manifest = _load_manifest(args.manifest)
    profile = load_profile(args.profile)
    engine = _build_engine(_database_url())
    with engine.connect() as connection:
        ensure_utc(connection)
        _check_tables_in_perf_schema(connection)
        writer = BulkWriter(connection, schema=PERF_SCHEMA)
        stats = collect_stats(
            writer,
            expected_counts=manifest["expected_counts"],
            pii_hits=[],
            seed=profile.seed,
            profile_sha256=profile.sha256,
            schema_revision=manifest["schema_revision"],
        )
    result: dict[str, Any] = {
        "status": "ok",
        "command": "verify",
        "failed_checks": stats["failed_checks"],
        "pii_hit_count": stats["pii_hit_count"],
        "dataset_sha256": stats["dataset_sha256"],
        "expected_sha256": manifest["expected_sha256"].get("dataset"),
        "canonical_equal": True,
        "compared_with": None,
    }
    result["canonical_equal"] = (
        stats["dataset_sha256"] == manifest["expected_sha256"].get("dataset")
    )
    if args.compare:
        other = json.loads(Path(args.compare).read_text(encoding="utf-8"))
        result["compared_with"] = _rel(args.compare)
        result["canonical_equal"] = (
            canonical_stats(stats) == canonical_stats(other)
        )
        result["compared_sha256"] = canonical_sha256(other)
    result["status"] = "ok" if (
        result["failed_checks"] == 0 and result["canonical_equal"]
    ) else "failed"
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "ok" else 1


def cmd_manifest(args: argparse.Namespace) -> int:
    """维护命令：把当前库里的基线哈希**冻结**进清单（维护用，非计划入口）。

    ⚠️ **基线哈希不得被自动改写** ⇒ ⇒ `generate` / `reset` 都不会碰清单 ⇒
    ⇒ 只有显式执行 `manifest --freeze` 才会改。
    """
    manifest_path: Path = args.manifest
    manifest = _load_manifest(manifest_path)
    profile = load_profile(args.profile)
    engine = _build_engine(_database_url())
    with engine.connect() as connection:
        ensure_utc(connection)
        _check_tables_in_perf_schema(connection)
        writer = BulkWriter(connection, schema=PERF_SCHEMA)
        stats = collect_stats(
            writer,
            expected_counts=manifest["expected_counts"],
            pii_hits=[],
            seed=profile.seed,
            profile_sha256=profile.sha256,
            schema_revision=manifest["schema_revision"],
        )
    manifest["profile_sha256"] = profile.sha256
    manifest["seed"] = profile.seed
    manifest["as_of_utc"] = profile.as_of_utc
    manifest["schema_revision"] = manifest["schema_revision"]
    manifest["expected_sha256"] = {
        c["object"]: c["table_sha256"] for c in stats["columns"]
    }
    manifest["expected_sha256"]["dataset"] = stats["dataset_sha256"]
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status": "ok",
                "command": "manifest",
                "manifest_file": _rel(manifest_path),
                "dataset_sha256": stats["dataset_sha256"],
                "failed_checks": stats["failed_checks"],
            },
            ensure_ascii=False,
        )
    )
    return 0 if stats["failed_checks"] == 0 else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="perf_seed.py",
        description="压测虚构数据集：生成 / 一键重置 / 校验",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=ROOT / "perf_seed_manifest.json",
        help="清单文件（默认 perf_seed_manifest.json）",
    )
    parser.add_argument(
        "--profile",
        type=Path,
        default=ROOT / "perf_data_profile.yaml",
        help="分布画像（默认 perf_data_profile.yaml）",
    )
    parser.add_argument(
        "--stats-out",
        type=Path,
        default=ROOT / "perf_stats.json",
        help="统计输出文件（默认 perf_stats.json）",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # ⚠️ **子命令也要能带这三个选项**（计划里的命令形态是
    #    `perf_seed.py generate --manifest perf_seed_manifest.json` ⇒ 选项在
    #    **子命令之后**）⇒ ⇒ 用 `parents=[common]` 让两种写法都能用。
    #    `default=SUPPRESS` ⇒ 子命令没给这个选项时**不覆盖**主解析器的取值。
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--manifest", type=Path, default=argparse.SUPPRESS)
    common.add_argument("--profile", type=Path, default=argparse.SUPPRESS)
    common.add_argument("--stats-out", type=Path, default=argparse.SUPPRESS)

    sub.add_parser(
        "generate",
        parents=[common],
        help="清空压测 schema → 重灌 → 统计",
    ).set_defaults(func=cmd_generate)
    reset_parser = sub.add_parser(
        "reset",
        parents=[common],
        help=f"一键重置（必须带 {CONFIRM_FLAG}）",
    )
    reset_parser.add_argument(
        CONFIRM_FLAG,
        dest="confirm_perf_reset",
        action="store_true",
        help="重置确认标志（**必须**显式给出，否则拒绝清库）",
    )
    reset_parser.set_defaults(func=cmd_reset)
    verify = sub.add_parser(
        "verify", parents=[common], help="重算统计 ⇒ 与清单/快照比较"
    )
    verify.add_argument("--compare", type=Path, help="要比较的历史统计快照（JSON）")
    verify.set_defaults(func=cmd_verify)
    manifest_cmd = sub.add_parser(
        "manifest", parents=[common], help="维护命令：冻结基线哈希进清单"
    )
    manifest_cmd.add_argument(
        "--freeze", action="store_true", help="（保留参数位，实际总是冻结）"
    )
    manifest_cmd.set_defaults(func=cmd_manifest)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except GuardError as exc:  # pragma: no cover - 闸门失败
        die(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
