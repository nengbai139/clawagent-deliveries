"""参数载体与无硬编码证明。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from task.config import DEFAULTS, load_settings  # noqa: E402


def test_env_overrides_and_rollback_restores_defaults(monkeypatch):
    defaults = load_settings()
    assert defaults.port == int(DEFAULTS["EMR_PORT"])
    assert defaults.cache_ttl_seconds == float(DEFAULTS["EMR_CACHE_TTL_SECONDS"])
    assert defaults.cache_max_entries == int(DEFAULTS["EMR_CACHE_MAX_ENTRIES"])
    assert defaults.batch_chunk_size == int(DEFAULTS["EMR_BATCH_CHUNK_SIZE"])
    assert defaults.perf_rounds == int(DEFAULTS["EMR_PERF_ROUNDS"])
    assert defaults.perf_p95_budget_ms == float(DEFAULTS["EMR_PERF_P95_BUDGET_MS"])

    monkeypatch.setenv("EMR_PORT", "9001")
    monkeypatch.setenv("EMR_CACHE_TTL_SECONDS", "0")
    monkeypatch.setenv("EMR_BATCH_CHUNK_SIZE", "64")
    changed = load_settings()
    assert changed.port == 9001
    assert changed.cache_ttl_seconds == 0.0
    assert changed.batch_chunk_size == 64

    monkeypatch.delenv("EMR_PORT")
    monkeypatch.delenv("EMR_CACHE_TTL_SECONDS")
    monkeypatch.delenv("EMR_BATCH_CHUNK_SIZE")
    rolled_back = load_settings()
    assert rolled_back == defaults


def test_no_hardcoded_config_values_in_solution():
    from scripts.check_config_ast import scan_hardcoded_literals

    assert scan_hardcoded_literals() == []
