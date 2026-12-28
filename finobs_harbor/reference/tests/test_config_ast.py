from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app import config

APP_DIR = Path(__file__).resolve().parents[1] / "app"
SCANNED_FILES = ["ledger_svc.py", "observe.py", "main.py"]
FORBIDDEN_SUBSTRINGS = ("postgresql://", "postgres://", "127.0.0.1", "localhost")
FORBIDDEN_PORT_LITERALS = {"5432", "55432", 5432, 55432}


def _string_constants(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    values: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            values.append(node.value)
    return values


def test_no_hardcoded_db_config_outside_config():
    for filename in SCANNED_FILES:
        path = APP_DIR / filename
        for value in _string_constants(path):
            for forbidden in FORBIDDEN_SUBSTRINGS:
                assert forbidden not in value, f"{filename} hardcodes {forbidden!r}: {value!r}"
            assert value not in FORBIDDEN_PORT_LITERALS, f"{filename} hardcodes port: {value!r}"

        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                assert node.attr != "environ", f"{filename} reads os.environ directly"
            if isinstance(node, ast.Constant) and isinstance(node.value, int):
                assert node.value not in (5432, 55432), f"{filename} hardcodes port integer"


def test_config_reads_env_overrides_and_defaults(monkeypatch):
    for key in (
        "FINOBS_DATABASE_URL",
        "FINOBS_LOG_LEVEL",
        "FINOBS_P95_WINDOW",
        "FINOBS_P95_SLA_MS",
    ):
        monkeypatch.delenv(key, raising=False)

    assert config.database_url() == "postgresql://finobs:finobs@127.0.0.1:55432/finobs"
    assert config.log_level() == "INFO"
    assert config.p95_window_size() == 1000
    assert config.p95_sla_ms() == 100.0

    monkeypatch.setenv("FINOBS_DATABASE_URL", "postgresql://u:p@db.example:5432/appdb")
    monkeypatch.setenv("FINOBS_LOG_LEVEL", "debug")
    monkeypatch.setenv("FINOBS_P95_WINDOW", "25")
    monkeypatch.setenv("FINOBS_P95_SLA_MS", "12.5")
    assert config.database_url() == "postgresql://u:p@db.example:5432/appdb"
    assert config.log_level() == "DEBUG"
    assert config.p95_window_size() == 25
    assert config.p95_sla_ms() == 12.5


def test_config_rejects_invalid_limits(monkeypatch):
    monkeypatch.setenv("FINOBS_P95_WINDOW", "1")
    assert config.p95_window_size() == 1
    monkeypatch.setenv("FINOBS_P95_WINDOW", "0")
    with pytest.raises(ValueError, match="FINOBS_P95_WINDOW must be >= 1"):
        config.p95_window_size()
    monkeypatch.setenv("FINOBS_P95_WINDOW", "not-a-number")
    with pytest.raises(ValueError):
        config.p95_window_size()
    monkeypatch.setenv("FINOBS_P95_WINDOW", "10")
    monkeypatch.setenv("FINOBS_P95_SLA_MS", "0.5")
    assert config.p95_sla_ms() == 0.5
    monkeypatch.setenv("FINOBS_P95_SLA_MS", "0")
    with pytest.raises(ValueError, match="FINOBS_P95_SLA_MS must be > 0"):
        config.p95_sla_ms()
    monkeypatch.setenv("FINOBS_P95_SLA_MS", "-5")
    with pytest.raises(ValueError, match="FINOBS_P95_SLA_MS must be > 0"):
        config.p95_sla_ms()
