#!/usr/bin/env python3
"""压测实验台的迁移与种子数据（订单 #2982）。

用法：

    python scripts/seed_lab.py --env-file config/baseline.env

流程（口径固定，基线与调优两轮**完全一样**）：

1. `alembic upgrade head` 建表（沿用客户统一技术约定的 Alembic 迁移链）；
2. **清空** `lab_tenants` / `lab_records` ⇒ 两轮起始状态一致；
3. 用**固定随机种子**写入虚构数据（100 家会员企业 × 每家 N 条记录）⇒
   同 seed ⇒ 同数据；**不含任何真实个人信息或企业信息**；
4. `VACUUM ANALYZE` ⇒ 两轮起始的统计信息一致。

⚠️ **不写死连接串**：连接串来自 env 文件 / 环境变量（`APP_DATABASE_URL`）。
"""

from __future__ import annotations

import argparse
import os
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import text  # noqa: E402

from bench_app.db import build_lab_engine  # noqa: E402
from bench_app.models import deterministic_uuid  # noqa: E402
from bench_app.settings import LabSettings, load_settings  # noqa: E402

STATUSES = ("draft", "active", "archived")


def run_migrations(database_url: str) -> None:
    """跑 Alembic 迁移（连接串只从环境变量读）。"""
    from alembic import command
    from alembic.config import Config

    os.environ["APP_DATABASE_URL"] = database_url
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    command.upgrade(config, "head")
    print("migrations: upgraded to head")


def seed(settings: LabSettings) -> tuple[int, int]:
    """清空并写入固定种子的虚构数据，返回 (租户数, 记录数)。"""
    engine = build_lab_engine(settings)
    rng = random.Random(settings.seed)
    now = datetime.now(timezone.utc)

    tenants = []
    for index in range(settings.tenants):
        tenants.append(
            {
                "id": deterministic_uuid(settings.seed, "tenant", index),
                "org_id": deterministic_uuid(settings.seed, "org", index),
                "site_id": deterministic_uuid(settings.seed, "site", index),
                "name": f"虚构会员企业{index:03d}",
                "created_at": now - timedelta(days=index),
                "created_by": deterministic_uuid(settings.seed, "user", index % 20),
                "updated_at": now - timedelta(days=index),
                "deleted_at": None,
            }
        )

    records = []
    for tenant_index, tenant in enumerate(tenants):
        for record_index in range(settings.records_per_tenant):
            records.append(
                {
                    "id": deterministic_uuid(
                        settings.seed, "record", tenant_index * settings.records_per_tenant + record_index
                    ),
                    "org_id": tenant["org_id"],
                    "site_id": tenant["site_id"],
                    "tenant_id": tenant["id"],
                    "title": f"虚构业务记录{tenant_index:03d}-{record_index:03d}",
                    "amount_cents": rng.randint(100, 9_999_900),
                    "status": STATUSES[record_index % len(STATUSES)],
                    "seq": 0,
                    "created_at": now - timedelta(hours=tenant_index),
                    "created_by": tenant["created_by"],
                    "updated_at": now - timedelta(hours=tenant_index),
                    "deleted_at": None,
                }
            )

    with engine.begin() as connection:
        connection.execute(text("TRUNCATE lab_records, lab_tenants"))
        connection.execute(
            text(
                "INSERT INTO lab_tenants "
                "(id, org_id, site_id, name, created_at, created_by, updated_at, deleted_at) "
                "VALUES (:id, :org_id, :site_id, :name, :created_at, :created_by, :updated_at, :deleted_at)"
            ),
            tenants,
        )
        connection.execute(
            text(
                "INSERT INTO lab_records "
                "(id, org_id, site_id, tenant_id, title, amount_cents, status, seq, "
                " created_at, created_by, updated_at, deleted_at) "
                "VALUES (:id, :org_id, :site_id, :tenant_id, :title, :amount_cents, :status, :seq, "
                " :created_at, :created_by, :updated_at, :deleted_at)"
            ),
            records,
        )
    # ⚠️ **VACUUM 不能跑在事务里** ⇒ 单独用自动提交连接执行
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(text("VACUUM ANALYZE lab_records"))
        connection.execute(text("VACUUM ANALYZE lab_tenants"))
    engine.dispose()
    return len(tenants), len(records)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="压测实验台建表与种子数据")
    parser.add_argument("--env-file", required=True, help="env 配置文件路径")
    parser.add_argument("--skip-migrations", action="store_true", help="跳过 Alembic 迁移")
    args = parser.parse_args(argv)

    settings = load_settings(args.env_file)
    if not args.skip_migrations:
        run_migrations(settings.database_url)
    tenant_count, record_count = seed(settings)
    print(
        f"seeded: seed={settings.seed} tenants={tenant_count} records={record_count} "
        f"(全部为虚构数据)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
