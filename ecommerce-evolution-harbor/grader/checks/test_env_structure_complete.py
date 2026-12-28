"""验收标准 1：Harbor 任务环境五类交付物齐全、路径正确、环境可稳定复现。"""

from __future__ import annotations

import ast
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

REQUIRED_PATHS = [
    "TASK.md",
    "env/docker-compose.yml",
    "env/init.sql",
    "env/seed.py",
    "reference/migrations/001_orders_baseline.up.sql",
    "reference/migrations/001_orders_baseline.down.sql",
    "reference/migrations/002_order_events.up.sql",
    "reference/migrations/002_order_events.down.sql",
    "reference/migrations/003_sku_inventory.up.sql",
    "reference/migrations/003_sku_inventory.down.sql",
    "reference/api/__init__.py",
    "reference/api/db.py",
    "reference/api/orders.py",
    "reference/api/inventory.py",
    "reference/api/errors.py",
    "reference/api/validation.py",
    "grader/grade.py",
    "grader/local_fallback.py",
    "grader/checks/runner.py",
    "grader/mutants/run_mutants.py",
    "grader/mutants/report.json",
    "grader/audit/trial_log.json",
    "MILESTONES.md",
    "DEPENDENCY.md",
    "AUDIT.md",
    "SOURCES.md",
    "LICENSE.md",
]


def test_env_structure_complete() -> None:
    missing = [rel for rel in REQUIRED_PATHS if not (ROOT / rel).is_file()]
    assert not missing, f"missing deliverables: {missing}"
    empty_files = [rel for rel in REQUIRED_PATHS if not (ROOT / rel).read_text(encoding="utf-8").strip()]
    assert not empty_files, f"empty deliverables: {empty_files}"

    # 环境稳定复现：compose 端口与 TASK.md 中的 DSN 端口一致
    compose = (ROOT / "env/docker-compose.yml").read_text(encoding="utf-8")
    task = (ROOT / "TASK.md").read_text(encoding="utf-8")
    assert re.search(r'- "55432:5432"', compose), "docker-compose must publish 55432:5432"
    assert "localhost:55432" in task, "TASK.md DSN must use port 55432"
    assert "postgres:16-alpine" in compose
    assert "init.sql:/docker-entrypoint-initdb.d/01_init.sql" in compose

    # 三轮迁移成对存在，顺序前缀 001/002/003
    up_files = sorted((ROOT / "reference/migrations").glob("*.up.sql"))
    down_files = sorted((ROOT / "reference/migrations").glob("*.down.sql"))
    assert [p.name[:3] for p in up_files] == ["001", "002", "003"]
    assert [p.name[:3] for p in down_files] == ["001", "002", "003"]

    # 初始 schema 只建 orders 骨架，保证空提交必然失败
    init_sql = (ROOT / "env/init.sql").read_text(encoding="utf-8")
    conn = sqlite3.connect(":memory:")
    try:
        conn.executescript(init_sql)
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        columns = [row[1] for row in conn.execute("PRAGMA table_info('orders')").fetchall()]
    finally:
        conn.close()
    assert tables == {"orders"}, f"init.sql tables must be only orders, got {tables}"
    assert columns == ["order_id"], f"init.sql orders skeleton columns, got {columns}"

    # 配置载体：参考解 python 无硬编码连接串/凭证/绝对构建路径（AST 扫描）
    offenders: list[str] = []
    for py_file in sorted((ROOT / "reference/api").glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                value = node.value
                if re.search(r"postgresql://[^\"']*@", value):
                    offenders.append(f"{py_file.name}: hardcoded credentialed DSN {value!r}")
                if "harbor_local_dev_pw" in value:
                    offenders.append(f"{py_file.name}: hardcoded password")
                if value.startswith("/data/") or value.startswith("/home/"):
                    offenders.append(f"{py_file.name}: hardcoded absolute path {value!r}")
    assert not offenders, f"hardcoded config found in reference API: {offenders}"
    assert "--dsn" in task and "--backend" in task, "TASK.md must document config carriers"
    assert (ROOT / "grader/local_fallback.py").is_file(), "SQLite fallback must exist"

    # seed.py CLI 可运行（帮助信息退出码 0）
    seed_help = subprocess.run(
        [sys.executable, str(ROOT / "env/seed.py"), "--help"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert seed_help.returncode == 0, seed_help.stderr
    assert "--round" in seed_help.stdout and "--db" in seed_help.stdout


def test_task_description_has_three_rounds() -> None:
    task = (ROOT / "TASK.md").read_text(encoding="utf-8")
    for round_no in (1, 2, 3):
        assert f"### Round {round_no}" in task, f"TASK.md missing Round {round_no} section"
    # 三轮核心交付对象与约束
    for keyword in (
        "orders",
        "order_events",
        "sku_inventory",
        "inventory_reservations",
        "SELECT ... FOR UPDATE",
        "UNIQUE (order_id, sku_id)",
        "BEGIN IMMEDIATE",
        "event_seq",
        "ReservationConflictError",
        "InsufficientStockError",
    ):
        assert keyword in task, f"TASK.md missing keyword: {keyword}"
    # 启动/种子/判分/完成判据命令齐全
    for command_fragment in (
        "docker compose up -d",
        "python env/seed.py --round 1",
        "python grader/grade.py --reference --backend sqlite",
        "python grader/grade.py --empty --backend sqlite",
        "python grader/grade.py --submission workspace --backend sqlite",
        "完成判据",
    ):
        assert command_fragment in task, f"TASK.md missing command/criteria: {command_fragment}"
    assert "FICT-" in task and "虚构" in task, "data provenance statement missing"
