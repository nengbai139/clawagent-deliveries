#!/usr/bin/env python3
"""PostgreSQL 关键参数的对照探针（订单 #2982）。

⚠️ **为什么单独写一个探针**：主压测（`scripts/run_benchmark.py`）量的是**应用侧
连接池**的行为（请求 P95、连接等待）；而 `work_mem` / `shared_buffers` 这类
**数据库侧参数**的影响，藏在单条查询的执行计划里 ⇒ 用一个**固定查询**
在两套参数下各跑一遍，把执行计划与耗时摆出来 ⇒ 参数建议才有依据
（而不是「据说调大更快」）。

探针内容：

1. **work_mem 敏感查询**：排序量刚好**超过 work_mem**、但**不超过 2×work_mem**
   的数据集（`BENCH_PROBE_ROWS` 行）⇒ work_mem=4MB 时排序要**落盘**
   （external merge Disk），work_mem=8MB 时可以**全内存**（quicksort Memory）
   ⇒ 直接从执行计划上看出差别；
2. **shared_buffers 效果**：读 `pg_stat_database` 的**缓存命中率**
   （blks_hit / (blks_hit + blks_read)）⇒ 说明「数据是否被缓存住」；
3. 打印当前 `max_connections` / `shared_buffers` / `work_mem`（证据）。

用法：

    python scripts/pg_param_probe.py --env-file config/baseline.env --label baseline
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import text  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

from bench_app.settings import load_settings  # noqa: E402

DEFAULT_ROWS = 100_000
DEFAULT_REPEATS = 10


def probe(engine, rows: int, repeats: int) -> dict[str, object]:
    with engine.connect() as connection:
        connection.execute(
            text("CREATE TEMP TABLE probe_rows (amount_cents integer, tenant_id integer)")
        )
        connection.execute(
            text(
                "INSERT INTO probe_rows "
                "SELECT (random() * 10000000)::integer, (i % 100)::integer "
                "FROM generate_series(1, :rows) AS i"
            ),
            {"rows": rows},
        )
        connection.execute(text("ANALYZE probe_rows"))

        query = text(
            "WITH ordered AS MATERIALIZED ("
            "  SELECT amount_cents, tenant_id FROM probe_rows ORDER BY amount_cents, tenant_id"
            ") SELECT count(*) AS n, sum(amount_cents) AS total FROM ordered"
        )
        plan = connection.execute(
            text(
                "EXPLAIN (ANALYZE, BUFFERS) " + str(query.compile(compile_kwargs={"literal_binds": True}))
            )
        ).scalars().all()

        durations: list[float] = []
        for _ in range(repeats):
            started = time.perf_counter()
            connection.execute(query).scalar()
            durations.append((time.perf_counter() - started) * 1000.0)

        cache_hit = connection.execute(
            text(
                "SELECT blks_hit, blks_read FROM pg_stat_database "
                "WHERE datname = current_database()"
            )
        ).one()
    hit, read = int(cache_hit[0]), int(cache_hit[1])
    hit_ratio = (hit / (hit + read)) if (hit + read) else None
    return {
        "rows": rows,
        "repeats": repeats,
        "sort_ms_mean": statistics.mean(durations),
        "sort_ms_min": min(durations),
        "sort_ms_max": max(durations),
        "buffer_hit_ratio": round(hit_ratio, 6) if hit_ratio is not None else None,
        "plan": [line for line in plan],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PostgreSQL 参数对照探针（订单 #2982）")
    parser.add_argument("--env-file", required=True)
    parser.add_argument("--label", default="probe", help="本轮标签（写进输出）")
    parser.add_argument("--rows", type=int, default=DEFAULT_ROWS)
    parser.add_argument("--repeats", type=int, default=DEFAULT_REPEATS)
    parser.add_argument("--output", help="把结果写成 JSON 文件")
    args = parser.parse_args(argv)

    settings = load_settings(args.env_file)
    engine = create_engine(settings.database_url, poolclass=NullPool, future=True)
    try:
        with engine.connect() as connection:
            pg_params = {
                name: str(connection.execute(text(f"SHOW {name}")).scalar_one())
                for name in ("max_connections", "shared_buffers", "work_mem")
            }
        result = probe(engine, args.rows, args.repeats)
    finally:
        engine.dispose()

    payload = {"label": args.label, "pg_params": pg_params, **result}
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
