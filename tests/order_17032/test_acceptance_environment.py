"""订单 17032 验收标准 1：Harbor 任务环境四件套齐全、可稳定复现。"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
HARBOR = REPO_ROOT / "harbor_ecom_perf"

REQUIRED_FILES = [
    "TASK.md",
    "docker-compose.yml",
    "Dockerfile",
    "requirements.txt",
    "workspace/migration/up.sql",
    "workspace/migration/down.sql",
    "workspace/migration/seed.sql",
    "workspace/src/config.py",
    "workspace/src/db.py",
    "workspace/src/models.py",
    "workspace/src/schemas.py",
    "workspace/src/redis_client.py",
    "workspace/src/main.py",
    "workspace/src/api/order.py",
    "workspace/tests/conftest.py",
    "reference_solution/src/api/order.py",
    "reference_solution/src/db.py",
    "reference_solution/migration/up.sql",
    "grader/run.py",
    "grader/config.py",
    "grader/locustfile.py",
    "grader/checks/capacity_check.py",
    "grader/checks/correctness_check.py",
    "grader/checks/mutation_check.py",
    "grader/checks/anti_cheat_check.py",
    "tests/test_capacity_check.py",
    "tests/test_grader_contract.py",
    "tests/test_offline_integration.py",
    "mutation_test/report.md",
    "MILESTONES.md",
    "SOURCES.md",
    "LICENSE.md",
    "model_trial.md",
    "anti_cheat_audit.md",
]


def test_acceptance1_harbor_environment_complete_and_reproducible():
    missing = [relative for relative in REQUIRED_FILES if not (HARBOR / relative).is_file()]
    assert missing == [], f"missing harbor deliverables: {missing}"

    for relative in REQUIRED_FILES:
        size = (HARBOR / relative).stat().st_size
        assert size > 0, f"empty deliverable: {relative}"

    # docker compose / Dockerfile: images, healthcheck ports and connection
    # strings must agree with TASK.md (default 5432 / 6379 / 8000).
    compose = (HARBOR / "docker-compose.yml").read_text(encoding="utf-8")
    for token in [
        "postgres:16",
        "redis:7.0",
        '"5432:5432"',
        '"6379:6379"',
        '"8000:8000"',
        "postgresql+psycopg2://harbor:harbor@postgres:5432/harbor_ecom",
        "redis://redis:6379/0",
        "APP_TARGET",
        "/health",
        "service_healthy",
    ]:
        assert token in compose, f"docker-compose.yml missing {token!r}"

    dockerfile = (HARBOR / "Dockerfile").read_text(encoding="utf-8")
    assert "EXPOSE 8000" in dockerfile
    assert "--port 8000" in dockerfile
    assert "requirements.txt" in dockerfile

    task = (HARBOR / "TASK.md").read_text(encoding="utf-8")
    for token in [
        "postgresql+psycopg2://harbor:harbor@127.0.0.1:5432/harbor_ecom",
        "redis://127.0.0.1:6379/0",
        "http://127.0.0.1:8000",
        "docker compose up -d",
        "uk_orders_order_id",
        "order_id",
        "user_id",
        "product_ids",
        "amount_cents",
        "created_at",
        "500",
        "800",
        "0.1%",
        "HARBOR_P95_MS_LIMIT",
        "HARBOR_RPS_MIN",
        "HARBOR_ERROR_RATE_MAX_PCT",
        "HARBOR_APP_WORKERS",
    ]:
        assert token in task, f"TASK.md missing {token!r}"

    requirements = (HARBOR / "requirements.txt").read_text(encoding="utf-8")
    pinned = [line for line in requirements.splitlines() if line and not line.startswith("#")]
    assert len(pinned) >= 8
    assert all("==" in line for line in pinned), pinned
    for package in ["fastapi", "uvicorn", "sqlalchemy", "psycopg2-binary", "redis", "pytest", "locust"]:
        assert re.search(rf"^{re.escape(package)}(\[.*\])?==\d", requirements, re.MULTILINE), package

    up = (HARBOR / "workspace/migration/up.sql").read_text(encoding="utf-8")
    down = (HARBOR / "workspace/migration/down.sql").read_text(encoding="utf-8")
    for table in ["users", "products", "orders", "order_items"]:
        assert f"CREATE TABLE IF NOT EXISTS {table}" in up
        assert f"DROP TABLE IF EXISTS {table}" in down
    for column in ["order_id", "user_id", "amount_cents", "created_at", "product_ids"]:
        if column != "product_ids":
            assert column in up
    assert "CONSTRAINT uk_orders_order_id UNIQUE (order_id)" in up
    assert "product_ids" in (HARBOR / "workspace/src/schemas.py").read_text(encoding="utf-8")

    seed = (HARBOR / "workspace/migration/seed.sql").read_text(encoding="utf-8")
    assert "generate_series(1, 100)" in seed
    assert "generate_series(1, 200)" in seed
    assert "synthetic-user-" in seed and "synthetic-product-" in seed
    assert "@" not in seed  # no synthetic e-mail or real PII pattern

    # workspace / reference_solution separation and tuning evidence
    ws_order = (HARBOR / "workspace/src/api/order.py").read_text(encoding="utf-8")
    ref_order = (HARBOR / "reference_solution/src/api/order.py").read_text(encoding="utf-8")
    ws_db = (HARBOR / "workspace/src/db.py").read_text(encoding="utf-8")
    ref_db = (HARBOR / "reference_solution/src/db.py").read_text(encoding="utf-8")
    assert ws_order != ref_order
    assert ws_db != ref_db
    assert "get_raw_redis" not in ws_order and "redis" not in ws_order
    assert "get_raw_redis" in ref_order and "_DECREMENT_LUA" in ref_order and "HINCRBY" in ref_order
    assert "execute_values" in ref_order
    assert 'get_int_env("DB_POOL_SIZE", 20)' in ref_db
    assert 'get_int_env("DB_POOL_SIZE", 5)' in ws_db
    assert (HARBOR / "workspace/migration/up.sql").read_text(encoding="utf-8") != (
        HARBOR / "reference_solution/migration/up.sql"
    ).read_text(encoding="utf-8")

    # app exposes health endpoint for compose healthcheck / grader readiness
    main_py = (HARBOR / "workspace/src/main.py").read_text(encoding="utf-8")
    assert '@app.get("/health"' in main_py

    # grade configuration defaults must match published TASK.md values
    from harbor_ecom_perf.grader import config

    thresholds = config.thresholds_from_env()
    assert thresholds.p95_ms_limit == 500.0
    assert thresholds.rps_min == 800.0
    assert thresholds.error_rate_max_pct == 0.1
    assert thresholds.rounds == 5
    assert config.app_port() == 8000
    assert config.app_workers() == 3
