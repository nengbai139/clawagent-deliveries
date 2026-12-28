"""验收标准 6：来源与授权说明覆盖全部文件；种子数据虚构、确定性、可追溯。"""

from __future__ import annotations

import re
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

IGNORED_PARTS = {"__pycache__", ".pytest_cache"}
IGNORED_SUFFIXES = {".pyc", ".pyo", ".db", ".sqlite3"}


def _all_files() -> list[Path]:
    files = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        if any(part in IGNORED_PARTS for part in path.parts):
            continue
        if path.suffix in IGNORED_SUFFIXES:
            continue
        files.append(path)
    return files


def _parse_sources() -> tuple[dict[str, list[str]], list[str]]:
    text = (ROOT / "SOURCES.md").read_text(encoding="utf-8")
    table_lines = [line.strip() for line in text.splitlines() if line.strip().startswith("|")]
    assert len(table_lines) >= 10, "SOURCES.md table missing or too small"
    header = [cell.strip() for cell in table_lines[0].strip("|").split("|")]
    for required in ("文件", "来源", "许可证", "允许训练", "允许改写"):
        assert any(required in cell for cell in header), f"SOURCES.md header missing {required}"
    rows: dict[str, list[str]] = {}
    for line in table_lines[2:]:
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) < 5:
            continue
        match = re.search(r"`([^`]+)`", cells[0])
        rel = match.group(1) if match else cells[0]
        rows[rel] = cells
    return rows, header


def test_sources_license_and_seed_provenance() -> None:
    rows, header = _parse_sources()
    assert rows, "SOURCES.md has no file rows"

    # 每个文件都有来源/许可证/允许训练/允许改写四项标注
    for rel, cells in rows.items():
        source, license_name, allow_train, allow_rewrite = cells[1:5]
        assert source.strip(), f"SOURCES.md empty source for {rel}"
        assert license_name.strip(), f"SOURCES.md empty license for {rel}"
        assert "是" in allow_train or allow_train.lower() in ("yes", "true"), (
            f"SOURCES.md must allow training for {rel}"
        )
        assert "是" in allow_rewrite or allow_rewrite.lower() in ("yes", "true"), (
            f"SOURCES.md must allow rewriting for {rel}"
        )
        assert (ROOT / rel).is_file(), f"SOURCES.md lists non-existent file: {rel}"

    actual_files = {
        path.relative_to(ROOT).as_posix()
        for path in _all_files()
    }
    listed_files = {
        rel for rel in rows
        if not rel.startswith("../") and (ROOT / rel).is_file()
    }
    missing = sorted(actual_files - listed_files)
    assert not missing, f"SOURCES.md does not cover files: {missing}"
    extra = sorted(listed_files - actual_files)
    assert not extra, f"SOURCES.md lists stale files: {extra}"

    license_text = (ROOT / "LICENSE.md").read_text(encoding="utf-8")
    for keyword in ("MIT License", "CC0", "AI Training and Rewrite Authorization", "fictional"):
        assert keyword in license_text, f"LICENSE.md missing {keyword}"
    sources_text = (ROOT / "SOURCES.md").read_text(encoding="utf-8")
    for keyword in ("虚构", "CC0", "MIT", "无真实个人信息", "无有效凭证"):
        assert keyword in sources_text, f"SOURCES.md missing declaration: {keyword}"

    # 种子数据：虚构前缀 + 固定种子确定性 + 幂等
    with tempfile.TemporaryDirectory(prefix="harbor-seed-provenance-") as tmp:
        tmp_path = Path(tmp)
        schema_script = "\n".join(
            [
                (ROOT / "env/init.sql").read_text(encoding="utf-8"),
                *[
                    path.read_text(encoding="utf-8")
                    for path in sorted((ROOT / "reference/migrations").glob("*.up.sql"))
                ],
            ]
        )
        db_a = tmp_path / "a.db"
        db_b = tmp_path / "b.db"
        for db_path in (db_a, db_b):
            conn = sqlite3.connect(str(db_path), isolation_level=None)
            try:
                conn.executescript(schema_script)
            finally:
                conn.close()

        seed_script = ROOT / "env/seed.py"
        first = subprocess.run(
            [sys.executable, str(seed_script), "--round", "3", "--db", str(db_a)],
            cwd=str(ROOT), capture_output=True, text=True, timeout=60,
        )
        assert first.returncode == 0, first.stderr
        assert "'orders': 10" in first.stdout and "'sku_inventory': 4" in first.stdout
        for round_no, expected_orders in ((1, 6), (2, 8)):
            other = tmp_path / f"round{round_no}.db"
            conn = sqlite3.connect(str(other), isolation_level=None)
            try:
                conn.executescript(schema_script)
            finally:
                conn.close()
            run = subprocess.run(
                [sys.executable, str(seed_script), "--round", str(round_no), "--db", str(other)],
                cwd=str(ROOT), capture_output=True, text=True, timeout=60,
            )
            assert run.returncode == 0, run.stderr
            assert f"'orders': {expected_orders}" in run.stdout

        second = subprocess.run(
            [sys.executable, str(seed_script), "--round", "3", "--db", str(db_b)],
            cwd=str(ROOT), capture_output=True, text=True, timeout=60,
        )
        assert second.returncode == 0, second.stderr

        again = subprocess.run(
            [sys.executable, str(seed_script), "--round", "3", "--db", str(db_a)],
            cwd=str(ROOT), capture_output=True, text=True, timeout=60,
        )
        assert again.returncode == 0, again.stderr
        assert "'orders': 0" in again.stdout, "seed must be idempotent"

        def dump(db_path: Path) -> dict[str, list[tuple]]:
            conn = sqlite3.connect(str(db_path))
            try:
                orders_cols = [row[1] for row in conn.execute("PRAGMA table_info('orders')")]
                for required in (
                    "order_id",
                    "sku_id",
                    "qty",
                    "unit_price_cents",
                    "status",
                    "created_at",
                ):
                    assert required in orders_cols, required
                return {
                    "orders": conn.execute(
                        "SELECT order_id, sku_id, qty, unit_price_cents, status, created_at "
                        "FROM orders ORDER BY order_id"
                    ).fetchall(),
                    "events": conn.execute(
                        "SELECT order_id, event_seq, from_status, to_status, actor, occurred_at "
                        "FROM order_events ORDER BY order_id, event_seq"
                    ).fetchall(),
                    "inventory": conn.execute(
                        "SELECT sku_id, available_qty, reserved_qty, updated_at "
                        "FROM sku_inventory ORDER BY sku_id"
                    ).fetchall(),
                }
            finally:
                conn.close()

        data_a = dump(db_a)
        data_b = dump(db_b)
        assert data_a == data_b, "seed data must be deterministic across runs"
        assert len(data_a["orders"]) == 10
        assert len(data_a["inventory"]) == 4
        for order_id, sku_id, qty, price, status, created_at in data_a["orders"]:
            assert order_id.startswith("FICT-R3-"), order_id
            assert sku_id.startswith("FICT-SKU-"), sku_id
            assert isinstance(qty, int) and qty > 0
            assert isinstance(price, int) and price >= 0
            assert status in ("pending", "paid", "shipped", "cancelled")
            assert created_at.endswith("Z")
            for value in (order_id, sku_id, status, created_at):
                assert "@" not in value and "password" not in value.lower()
