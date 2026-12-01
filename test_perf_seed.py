"""压测数据集的自动化测试（订单 2961 · S4-PERF-001）。

覆盖（对应投标方案 §5 的三条验收标准）：

| 验收标准 | 用例 |
|---|---|
| 5.1 生成规模与统计 | `test_counts_match_expected_exactly`、`test_active_count_equals_total`、`test_chunk_count_is_exactly_100000`、`test_foreign_keys_are_intact`、`test_migrated_schema_matches_spec` |
| 5.2 重置与基线一致 | `test_two_resets_produce_identical_baseline`、`test_reset_requires_confirmation`、`test_reset_requires_perf_environment`、`test_profile_hash_mismatch_refuses_reset`、`test_verify_cli_reports_canonical_equal` |
| 5.3 个人信息隔离 | `test_pii_scanner_flags_positive_samples`、`test_pii_scanner_accepts_negative_samples`、`test_generated_dataset_has_no_pii`、`test_non_scanned_columns_come_from_closed_vocabularies` |
| 额外（工程口径） | `test_transaction_rolls_back_on_failure`、`test_only_perf_schema_is_touched`、`test_distribution_follows_profile`、`test_crm_mock_is_the_switch_point` |

⚠️ **跑测试会重写压测 schema**：本套测试会**清空并重建** `perf` schema 里的
数据 ⇒ ⇒ 请在**压测库**上跑（`PERF_DATABASE_URL` 指向压测库）。

⚠️ **验收只认 PostgreSQL 16**：必须设置可连通的 `PERF_DATABASE_URL`
（`postgresql+psycopg://...`），先跑压测专用 Alembic 链再建数据。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.perf.crm_mock import CrmCoreMockProvider  # noqa: E402
from app.perf.generator import PerfDataGenerator  # noqa: E402
from app.perf.pii import NEGATIVE_SAMPLES, POSITIVE_SAMPLES, PiiScanner  # noqa: E402
from app.perf.prng import capped_allocation, largest_remainder  # noqa: E402
from app.perf.profile import load_profile  # noqa: E402
from app.perf.schema import PERF_SCHEMA, TABLE_SPECS  # noqa: E402
from app.perf.stats import canonical_stats, collect_stats  # noqa: E402
from app.perf.writer import BulkWriter, ensure_utc  # noqa: E402

PROFILE_PATH = ROOT / "perf_data_profile.yaml"
MANIFEST_PATH = ROOT / "perf_seed_manifest.json"
CLI = ROOT / "perf_seed.py"

#: 会话级：整套测试只生成一次数据（68.8 万行 ⇒ 约 1 分钟）
SESSION_SCOPE = "session"


# ──────────────────────────── 夹具 ────────────────────────────


@pytest.fixture(scope=SESSION_SCOPE)
def profile():
    return load_profile(PROFILE_PATH)


@pytest.fixture(scope=SESSION_SCOPE)
def database_url() -> str:
    """压测库连接串：必须 `PERF_DATABASE_URL` 指向 PostgreSQL 16。

    ⚠️ **为什么这里是「报错」而不是「跳过」**（实测 2026-12-01，订单 #2889
    评审退回整改的同款问题）：

    若「没配压测库」只是 `pytest.skip` ⇒ ⇒ pytest 的**退出码仍是 0**
    ⇒ ⇒ 评审/CI 看到「全绿」⇒ ⇒ 而真相是**那 15 条压测用例一条没跑**
    ⇒ ⇒ ⇒ 这是**假绿** ⇒ ⇒ ⇒ 所以这里**必须报错**（退出码非 0）。

    ⚠️ **SQLite 同理**：SQLite 冒烟出来的绿灯**不能当交付证据**。
    """
    url = os.getenv("PERF_DATABASE_URL", "").strip()
    if not url:
        pytest.fail(
            "未设置 PERF_DATABASE_URL ⇒ 压测路径需要 PostgreSQL 16 压测库\n"
            "例：export PERF_DATABASE_URL='postgresql+psycopg://claw:claw@127.0.0.1:55432/claw2961'\n"
            "（不配就报错而不是跳过 ⇒ 免得「一条没跑」被当成「全绿」）",
            pytrace=False,
        )
    if url.startswith("sqlite"):
        pytest.fail(
            "PERF_DATABASE_URL 指向 SQLite ⇒ 验收口径只认 PostgreSQL 16\n"
            "（SQLite 冒烟绿灯不能当交付证据）",
            pytrace=False,
        )
    try:
        engine = create_engine(url)
        with engine.connect():
            pass
        engine.dispose()
    except Exception as exc:  # pragma: no cover - 环境问题
        pytest.fail(f"PERF_DATABASE_URL 连不上（{exc}）⇒ 请给可用的 PostgreSQL 16 压测库。")
    return url


@pytest.fixture(scope=SESSION_SCOPE)
def engine(database_url):
    """建好压测 schema 的引擎（跑压测专用 Alembic 链）。"""
    _run_alembic(database_url)
    eng = create_engine(database_url, future=True)
    with eng.connect() as connection:
        ensure_utc(connection)
    yield eng
    eng.dispose()


@pytest.fixture(scope=SESSION_SCOPE)
def generated(engine, profile):
    """生成一次完整数据集（会话级 ⇒ 复用）。"""
    with engine.connect() as connection:
        with connection.begin():
            writer = BulkWriter(connection, schema=PERF_SCHEMA)
            writer.truncate_all(TABLE_SPECS)
            generator = PerfDataGenerator(profile)
            result = generator.generate(writer)
            stats = collect_stats(
                writer,
                expected_counts=profile.expected_counts,
                pii_hits=result.pii_hits,
                seed=profile.seed,
                profile_sha256=profile.sha256,
                schema_revision="0001_perf_schema",
            )
    return {"result": result, "stats": stats, "profile": profile}


# ──────────────────────────── 工具 ────────────────────────────


def _run_alembic(database_url: str) -> None:
    env = dict(os.environ)
    env["PERF_DATABASE_URL"] = database_url
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic_perf.ini", "upgrade", "head"],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, (
        f"压测迁移失败：\n{proc.stdout}\n{proc.stderr}"
    )


def _run_cli(args: list[str], database_url: str, *, environment: str = "perf"):
    env = dict(os.environ)
    env["PERF_DATABASE_URL"] = database_url
    if environment is None:
        env.pop("PERF_ENVIRONMENT", None)
    else:
        env["PERF_ENVIRONMENT"] = environment
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
    )


def _table_counts(engine) -> dict[str, int]:
    counts: dict[str, int] = {}
    with engine.connect() as connection:
        writer = BulkWriter(connection, schema=PERF_SCHEMA)
        for spec in TABLE_SPECS:
            counts[spec.name] = writer.count(spec.name)
    return counts


# ─────────────────── 5.1 生成规模与统计 ───────────────────


def test_counts_match_expected_exactly(engine, generated, profile):
    """八张表的 `COUNT(*)` 与画像的 expected_counts **逐项精确相等**。"""
    counts = _table_counts(engine)
    expected = profile.expected_counts
    assert set(counts) == set(expected)
    for name in sorted(expected):
        assert counts[name] == expected[name], (
            f"{name} 行数 {counts[name]} ≠ 期望 {expected[name]}"
        )
    assert sum(counts.values()) == 688_000


def test_active_count_equals_total(engine, generated):
    """初始状态 `deleted_at` 全为空 ⇒ 有效数 == 总数。"""
    stats = generated["stats"]
    for column in stats["columns"]:
        assert column["active_count"] == column["total_count"], column
        assert column["orphan_count"] == 0, column
        assert column["pii_hit_count"] == 0, column


def test_chunk_count_is_exactly_100000(engine, profile):
    """切片**精确** 100000 条，且每篇文档 50 条。"""
    counts = _table_counts(engine)
    assert counts["document_chunks"] == 100_000
    assert counts["knowledge_documents"] == 2_000
    with engine.connect() as connection:
        writer = BulkWriter(connection, schema=PERF_SCHEMA)
        rows = writer.connection.exec_driver_sql(
            f"SELECT count(*) FROM {writer.qualified('document_chunks')} "
            f"WHERE chunk_index < 0 OR chunk_index >= 50"
        ).scalar()
        assert rows == 0
        distinct_docs = writer.connection.exec_driver_sql(
            f"SELECT count(DISTINCT document_id) FROM "
            f"{writer.qualified('document_chunks')}"
        ).scalar()
        assert distinct_docs == 2_000


def test_foreign_keys_are_intact(engine, generated):
    """外键完整性：不存在悬挂引用。"""
    stats = generated["stats"]
    assert all(c["orphan_count"] == 0 for c in stats["columns"])
    with engine.connect() as connection:
        writer = BulkWriter(connection, schema=PERF_SCHEMA)
        dangling = writer.connection.exec_driver_sql(
            f"SELECT count(*) FROM {writer.qualified('interactions')} i "
            f"LEFT JOIN {writer.qualified('contacts')} c ON i.contact_id = c.id "
            f"WHERE i.contact_id IS NOT NULL AND c.id IS NULL"
        ).scalar()
        assert dangling == 0
        dangling = writer.connection.exec_driver_sql(
            f"SELECT count(*) FROM {writer.qualified('document_chunks')} ch "
            f"LEFT JOIN {writer.qualified('knowledge_documents')} d "
            f"ON ch.document_id = d.id WHERE d.id IS NULL"
        ).scalar()
        assert dangling == 0


def test_migrated_schema_matches_spec(engine):
    """迁移建出来的表结构 == `app/perf/schema.py` 的规格（防漂移）。"""
    inspector = inspect(engine)
    schema = PERF_SCHEMA if engine.dialect.name == "postgresql" else None
    table_names = set(inspector.get_table_names(schema=schema))
    for spec in TABLE_SPECS:
        assert spec.name in table_names, f"缺表 {spec.name}"
        columns = {c["name"]: c for c in inspector.get_columns(spec.name, schema=schema)}
        assert set(columns) == set(spec.column_names), (
            f"{spec.name} 的列不一致：迁移={sorted(columns)} 规格={sorted(spec.column_names)}"
        )
        for col in spec.columns:
            assert bool(columns[col.name]["nullable"]) == col.nullable, (
                f"{spec.name}.{col.name} 的可空性不一致"
            )
        index_names = {
            i["name"] for i in inspector.get_indexes(spec.name, schema=schema)
        }
        for idx in spec.indexes:
            assert idx.name in index_names, f"{spec.name} 缺索引 {idx.name}"
        fk_names = {
            f["name"] for f in inspector.get_foreign_keys(spec.name, schema=schema)
        }
        for fk in spec.foreign_keys:
            assert fk.name in fk_names, f"{spec.name} 缺外键 {fk.name}"


def test_only_perf_schema_is_touched(engine):
    """压测表**只**在压测专用 schema 里（不污染应用 schema）。"""
    inspector = inspect(engine)
    if engine.dialect.name == "postgresql":
        for spec in TABLE_SPECS:
            assert spec.name in inspector.get_table_names(schema=PERF_SCHEMA)
            assert spec.name not in inspector.get_table_names(schema="public")
    else:
        # SQLite 没有 schema ⇒ 退化校验：表都在，且没有碰应用表
        names = set(inspector.get_table_names())
        for spec in TABLE_SPECS:
            assert spec.name in names


# ─────────────────── 5.2 重置与基线一致 ───────────────────


def test_two_resets_produce_identical_baseline(engine, generated, profile, tmp_path):
    """连续两次重置 ⇒ 统计快照（剔除运行字段后）逐字节相同。"""
    snapshots = []
    for i in range(2):
        with engine.connect() as connection:
            with connection.begin():
                writer = BulkWriter(connection, schema=PERF_SCHEMA)
                writer.truncate_all(TABLE_SPECS)
                result = PerfDataGenerator(profile).generate(writer)
                stats = collect_stats(
                    writer,
                    expected_counts=profile.expected_counts,
                    pii_hits=result.pii_hits,
                    seed=profile.seed,
                    profile_sha256=profile.sha256,
                    schema_revision="0001_perf_schema",
                    generated_at=f"2026-01-0{i + 1}T00:00:00+00:00",
                    elapsed_seconds=float(i),
                )
        snapshots.append(stats)
    assert canonical_stats(snapshots[0]) == canonical_stats(snapshots[1]), (
        "两次重置的统计快照不一致（剔除运行字段后逐字节比较失败）"
    )
    assert snapshots[0]["dataset_sha256"] == snapshots[1]["dataset_sha256"]
    # 清单里冻结的基线哈希必须与重置结果一致
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert snapshots[0]["dataset_sha256"] == manifest["expected_sha256"]["dataset"]


def test_reset_requires_confirmation(engine, database_url):
    """不带 `--confirm-perf-reset` ⇒ 拒绝执行（且不动数据）。"""
    before = _table_counts(engine)
    proc = _run_cli(
        ["reset", "--manifest", str(MANIFEST_PATH)], database_url
    )
    assert proc.returncode != 0, proc.stdout
    assert "confirm-perf-reset" in (proc.stderr + proc.stdout)
    assert _table_counts(engine) == before


def test_reset_requires_perf_environment(engine, database_url):
    """`PERF_ENVIRONMENT` 不是 perf ⇒ 拒绝清库（防误伤应用环境）。"""
    before = _table_counts(engine)
    proc = _run_cli(
        ["reset", "--manifest", str(MANIFEST_PATH), "--confirm-perf-reset"],
        database_url,
        environment=None,
    )
    assert proc.returncode != 0, proc.stdout
    assert "PERF_ENVIRONMENT" in (proc.stderr + proc.stdout)
    assert _table_counts(engine) == before


def test_profile_hash_mismatch_refuses_reset(engine, database_url, tmp_path):
    """画像被改过（哈希对不上）⇒ **清库前**就拒绝。"""
    before = _table_counts(engine)
    tampered = tmp_path / "perf_data_profile.yaml"
    tampered.write_bytes(PROFILE_PATH.read_bytes() + b"\n# tampered\n")
    proc = _run_cli(
        [
            "reset",
            "--manifest",
            str(MANIFEST_PATH),
            "--profile",
            str(tampered),
            "--confirm-perf-reset",
        ],
        database_url,
    )
    assert proc.returncode != 0, proc.stdout
    assert "哈希" in (proc.stderr + proc.stdout)
    assert _table_counts(engine) == before


def test_verify_cli_reports_canonical_equal(engine, generated, database_url, tmp_path):
    """`verify --compare` ⇒ canonical_equal=true、failed_checks=0。"""
    snapshot = tmp_path / "stats.json"
    snapshot.write_text(
        json.dumps(generated["stats"], ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    proc = _run_cli(
        [
            "verify",
            "--manifest",
            str(MANIFEST_PATH),
            "--compare",
            str(snapshot),
        ],
        database_url,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = json.loads(proc.stdout.strip().splitlines()[-1])
    assert payload["canonical_equal"] is True
    assert payload["failed_checks"] == 0
    assert payload["pii_hit_count"] == 0


def test_transaction_rolls_back_on_failure(engine, generated, monkeypatch, tmp_path):
    """生成中途失败 ⇒ **整笔回滚**，旧数据原样保留。"""
    import perf_seed

    before = _table_counts(engine)
    stats_out = tmp_path / "perf_stats.json"

    def boom(self, writer):  # pragma: no cover - 只为触发回滚
        raise RuntimeError("模拟生成失败")

    monkeypatch.setattr(perf_seed.PerfDataGenerator, "generate", boom)
    monkeypatch.setenv(
        "PERF_DATABASE_URL",
        engine.url.render_as_string(hide_password=False),
    )
    monkeypatch.setenv("PERF_ENVIRONMENT", "perf")

    args = perf_seed.build_parser().parse_args(
        [
            "reset",
            "--manifest",
            str(MANIFEST_PATH),
            "--stats-out",
            str(stats_out),
            "--confirm-perf-reset",
        ]
    )
    with pytest.raises(RuntimeError):
        perf_seed.cmd_reset(args)

    assert _table_counts(engine) == before, "失败后数据没有回滚！"
    assert not stats_out.exists(), "失败时不应写出统计文件"


# ─────────────────── 5.3 个人信息隔离 ───────────────────


def test_pii_scanner_flags_positive_samples():
    """真实格式的样例**必须**命中（大小写/全角/空格/连字符都要覆盖）。"""
    scanner = PiiScanner()
    for table, column, value in POSITIVE_SAMPLES:
        hits = scanner.scan_value(value, table=table, column=column)
        assert hits, f"真实格式样例没有命中：{table}.{column} = {value}"


def test_pii_scanner_accepts_negative_samples():
    """虚构替身样例**不得**误报。"""
    scanner = PiiScanner()
    for table, column, value in NEGATIVE_SAMPLES:
        hits = scanner.scan_value(value, table=table, column=column)
        assert not hits, (
            f"虚构样例被误报：{table}.{column} = {value} ⇒ {[h.rule for h in hits]}"
        )


def test_generated_dataset_has_no_pii(engine, generated):
    """全量扫描：八张表 + 生成源 ⇒ 命中数为 0。"""
    result = generated["result"]
    assert result.pii_hit_count == 0, [h.as_dict() for h in result.pii_hits[:5]]
    assert result.scanned_rows == 688_000
    stats = generated["stats"]
    assert stats["pii_hit_count"] == 0
    assert all(c["pii_hit_count"] == 0 for c in stats["columns"])


def test_non_scanned_columns_come_from_closed_vocabularies(engine, profile):
    """没逐行扫的列，取值必须来自**封闭词表**（不可能夹带个人信息）。"""
    vocab = profile.distribution
    closed = {
        ("organizations", "status"): set(vocab["enterprise_status_weights"]),
        ("organizations", "member_level"): set(vocab["member_levels"]),
        ("organizations", "industry"): set(vocab["industries"]),
        ("contacts", "status"): set(vocab["contacts"]["status_weights"]),
        ("interactions", "channel"): set(vocab["interactions"]["channels"]),
        ("interactions", "interaction_type"): set(vocab["interactions"]["types"]),
        ("interactions", "status"): set(vocab["interactions"]["statuses"]),
        ("demand_supply_items", "item_type"): set(vocab["demand_supply_items"]["item_types"]),
        ("demand_supply_items", "category"): set(vocab["demand_supply_items"]["categories"]),
        ("demand_supply_items", "status"): set(vocab["demand_supply_items"]["statuses"]),
        ("knowledge_documents", "doc_type"): set(vocab["knowledge_documents"]["types"]),
        ("knowledge_documents", "status"): set(vocab["knowledge_documents"]["statuses"]),
        ("events", "event_type"): set(vocab["events"]["types"]),
        ("events", "status"): set(vocab["events"]["statuses"]),
        ("event_registrations", "registration_status"): set(
            vocab["events"]["registration"]["statuses"]
        ),
        ("event_registrations", "source"): set(
            vocab["events"]["registration"]["sources"]
        ),
    }
    with engine.connect() as connection:
        writer = BulkWriter(connection, schema=PERF_SCHEMA)
        for (table, column), allowed in closed.items():
            rows = writer.connection.exec_driver_sql(
                f"SELECT DISTINCT {column} FROM {writer.qualified(table)}"
            ).fetchall()
            values = {r[0] for r in rows}
            unexpected = values - allowed
            assert not unexpected, (
                f"{table}.{column} 出现了词表之外的值：{sorted(unexpected)}"
            )


# ─────────────────── 分布（贴近真实业务） ───────────────────


def test_distribution_follows_profile(engine, generated, profile):
    """分布边界：月度权重、长尾、上下限都要成立。"""
    dist = profile.distribution
    with engine.connect() as connection:
        writer = BulkWriter(connection, schema=PERF_SCHEMA)
        # ① 互动记录按月分布（12 个月都有数据 ⇒ 不是均匀噪声）
        if writer.dialect == "postgresql":
            # ⚠️ **为什么要关 JIT**：本机（以及很多容器里的）PostgreSQL 没装
            #    libLLVM ⇒ 大聚合查询触发 JIT 编译 ⇒ 报
            #    `could not load library llvmjit.so` ⇒ ⇒ 显式关掉（只影响
            #    这条统计查询，不影响数据本身）。
            try:
                writer.connection.exec_driver_sql("SET jit = off")
            except Exception:  # pragma: no cover - 没编译 JIT 的 PG
                pass
        month_expr = (
            "to_char(happened_at AT TIME ZONE 'UTC', 'YYYY-MM')"
            if writer.dialect == "postgresql"
            else "strftime('%Y-%m', happened_at)"
        )
        rows = writer.connection.exec_driver_sql(
            f"SELECT {month_expr} AS ym, count(*) "
            f"FROM {writer.qualified('interactions')} GROUP BY ym ORDER BY ym"
        ).fetchall()
        months = {r[0]: r[1] for r in rows}
        assert len(months) == 12, f"月份数 {len(months)} ≠ 12"
        total = sum(months.values())
        for ym, cnt in months.items():
            share = cnt / total
            assert 0.005 <= share <= 0.20, f"{ym} 占比 {share:.3f} 越界"
        weights = dist["monthly_weights"]
        assert weights[0] < weights[5], "画像的月度权重应当是淡旺季形状"

        # ② 联系人长尾：每家企业的联系人数在 [min, max] 之间
        cfg = dist["contacts"]
        rows = writer.connection.exec_driver_sql(
            f"SELECT c.cnt FROM (SELECT enterprise_id, count(*) AS cnt "
            f"FROM {writer.qualified('contacts')} GROUP BY enterprise_id) c"
        ).fetchall()
        counts = [r[0] for r in rows]
        assert len(counts) == 5000
        assert min(counts) >= cfg["min_per_enterprise"]
        assert max(counts) <= cfg["max_per_enterprise"]
        assert max(counts) > min(counts), "没有长尾"

        # ③ 互动记录长尾：头部 10% 的企业贡献 > 30% 的互动
        rows = writer.connection.exec_driver_sql(
            f"SELECT c.cnt FROM (SELECT enterprise_id, count(*) AS cnt "
            f"FROM {writer.qualified('interactions')} GROUP BY enterprise_id) c "
            f"ORDER BY c.cnt DESC"
        ).fetchall()
        counts = [r[0] for r in rows]
        head = sum(counts[: len(counts) // 10])
        assert head / sum(counts) > 0.30, "互动记录的长尾不够明显"

        # ④ 供需条目：每家企业 0 ~ max_per_enterprise 条
        rows = writer.connection.exec_driver_sql(
            f"SELECT c.cnt FROM (SELECT enterprise_id, count(*) AS cnt "
            f"FROM {writer.qualified('demand_supply_items')} GROUP BY enterprise_id) c"
        ).fetchall()
        counts = [r[0] for r in rows]
        assert max(counts) <= dist["demand_supply_items"]["max_per_enterprise"]
        assert min(counts) >= 0

        # ⑤ 报名：总数精确、每场活动不超过上限
        rows = writer.connection.exec_driver_sql(
            f"SELECT c.cnt FROM (SELECT event_id, count(*) AS cnt "
            f"FROM {writer.qualified('event_registrations')} GROUP BY event_id) c"
        ).fetchall()
        counts = [r[0] for r in rows]
        assert sum(counts) == 50_000
        assert max(counts) <= dist["events"]["registration"]["max_per_event"]


def test_allocation_helper_respects_cap():
    """分配器：带上限、总量精确（长尾不能突破业务上限）。"""
    weights = [1.0 / ((i + 1) ** 1.1) for i in range(100)]
    alloc = capped_allocation(weights, 1000, cap=50, minimum=1)
    assert sum(alloc) == 1000
    assert max(alloc) <= 50
    assert min(alloc) >= 1
    # 最大余额法：份额之和恒等于总量
    assert sum(largest_remainder([1, 1, 1], 10)) == 10


# ─────────────────── CRM 替身（切换点） ───────────────────


def test_crm_mock_is_the_switch_point(profile):
    """CRM 替身提供必填字段（含 id/org_id/site_id），且取值全是虚构的。"""
    provider = CrmCoreMockProvider(seed=profile.seed)
    for obj in ("enterprise", "contact", "interaction"):
        required = provider.required_fields(obj)
        assert {"id", "org_id", "site_id"} <= set(required), obj
        assert provider.field_map(obj), obj
    payload = provider.enterprise_payload(
        key="0",
        ctx={
            "org_id": "urn:org:1",
            "site_id": "urn:site:1",
            "industry": "示例行业",
            "status": "active",
            "member_level": "basic",
            "employee_scale": 10,
            "seq": 1,
            "prefix": "示例",
        },
    )
    assert "（虚构）" in payload["name"]
    assert payload["credit_code"].startswith("TESTUSCC-")
    contact = provider.contact_payload(
        key="0:0",
        ctx={
            "seq": 1,
            "org_id": "urn:org:1",
            "site_id": "urn:site:1",
            "enterprise_id": "urn:ent:1",
            "status": "active",
            "title": "运营负责人",
            "city": "示例市",
            "district": "示例区",
            "street": "虚构路",
            "is_primary": True,
        },
    )
    assert contact["email"].endswith("@example.test")
    assert contact["mobile"].startswith("+86-000-TEST-")
    assert contact["id_card"].startswith("TESTID-")
    assert contact["name"].startswith("虚构人")


def test_profile_and_manifest_are_consistent(profile):
    """画像与清单一致（种子、规模、schema 版本）。"""
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["seed"] == profile.seed
    assert manifest["as_of_utc"] == profile.as_of_utc
    assert manifest["profile_sha256"] == profile.sha256
    assert manifest["schema"] == PERF_SCHEMA
    assert manifest["schema_revision"] == "0001_perf_schema"
    assert manifest["expected_counts"] == profile.expected_counts
    assert manifest["expected_sha256"]["dataset"]
