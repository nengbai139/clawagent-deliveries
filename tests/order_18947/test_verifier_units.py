"""Unit tests for the verifier's own boundary conventions and config wiring."""
from __future__ import annotations

import os
import random
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from verifier.assertions import FUNCTIONAL_CHECKS, REGRESSION_CHECKS  # noqa: E402
from verifier.config import load_config  # noqa: E402
from verifier.perf import SampleSummary, evaluate_rounds, percentile_left_closed  # noqa: E402
from verifier.trap import _is_bare_orders_count, _is_unbounded_full_scan  # noqa: E402


class TestPercentileBoundary(unittest.TestCase):
    def test_p95_50_samples_is_47th_value(self):
        values = [float(i) for i in range(1, 51)]
        random.Random(18947).shuffle(values)
        self.assertEqual(percentile_left_closed(values, 0.95), 47.0)

    def test_p95_small_sample_floor_rank(self):
        # rank = floor(0.95 * 3) = 2 -> 2nd value ascending
        self.assertEqual(percentile_left_closed([30.0, 10.0, 20.0], 0.95), 20.0)
        self.assertEqual(percentile_left_closed([30.0, 10.0, 20.0], 1.0), 30.0)

    def test_percentile_rejects_empty(self):
        with self.assertRaises(ValueError):
            percentile_left_closed([], 0.95)


def _summary(p95_ms: float, requests: int, errors: int) -> SampleSummary:
    return SampleSummary(
        endpoint="list",
        requests=requests,
        errors=errors,
        error_rate=errors / requests if requests else 1.0,
        p50_ms=p95_ms,
        p95_ms=p95_ms,
        max_ms=p95_ms,
        min_ms=p95_ms,
    )


class TestPerfEvaluation(unittest.TestCase):
    def _round(self, list_p95: float, detail_p95: float, errors: int = 0) -> dict:
        return {
            "list": _summary(list_p95, 50, errors),
            "detail": _summary(detail_p95, 50, 0),
        }

    def test_p95_equal_threshold_passes(self):
        cfg = load_config()
        result = evaluate_rounds([self._round(300.0, 300.0)] * 3, cfg)
        self.assertTrue(result.passed, result.failures)
        self.assertEqual(result.error_rate, 0.0)

    def test_p95_above_threshold_fails(self):
        cfg = load_config()
        result = evaluate_rounds([self._round(300.5, 1.0)] * 3, cfg)
        self.assertFalse(result.passed)
        self.assertIn("list P95", result.failures[0])

    def test_median_across_rounds(self):
        # median of [1, 500, 2] = 2 -> passes even though one round is slow
        cfg = load_config()
        result = evaluate_rounds(
            [self._round(1.0, 1.0), self._round(500.0, 500.0), self._round(2.0, 2.0)], cfg
        )
        self.assertAlmostEqual(result.list_p95_ms, 2.0)
        self.assertTrue(result.passed)

    def test_error_rate_boundary(self):
        cfg = load_config()
        three_rounds = [self._round(1.0, 1.0)] * 3
        ok = evaluate_rounds(three_rounds, cfg)
        self.assertTrue(ok.passed)
        # 1 error out of 300 requests = 0.00333 > 0.001 -> fail
        bad = evaluate_rounds([self._round(1.0, 1.0, errors=1)] * 3, cfg)
        self.assertFalse(bad.passed)
        self.assertTrue(any("error_rate" in f for f in bad.failures))


class TestConfigEnvOverrides(unittest.TestCase):
    def test_defaults(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            cfg = load_config()
        self.assertEqual(cfg.p95_ms, 300.0)
        self.assertEqual(cfg.p95_quantile, 0.95)
        self.assertEqual(cfg.max_error_rate, 0.001)
        self.assertEqual(cfg.rounds, 3)
        self.assertEqual(cfg.iterations, 50)
        self.assertEqual(cfg.workspace_port, 4173)
        self.assertEqual(cfg.reference_port, 4174)

    def test_env_overrides_and_arg_overrides(self):
        env = {
            "VERIFY_P95_MS": "250",
            "VERIFY_ERROR_RATE": "0.002",
            "VERIFY_ROUNDS": "1",
            "VERIFY_ITERATIONS": "10",
            "VERIFY_WORKSPACE_PORT": "5101",
            "VERIFY_REFERENCE_PORT": "5102",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            cfg = load_config({"rounds": 2})
        self.assertEqual(cfg.p95_ms, 250.0)
        self.assertEqual(cfg.max_error_rate, 0.002)
        self.assertEqual(cfg.rounds, 2)  # explicit CLI override wins over env
        self.assertEqual(cfg.iterations, 10)
        self.assertEqual(cfg.workspace_port, 5101)
        self.assertEqual(cfg.reference_port, 5102)


class TestRegistryAndTrapHelpers(unittest.TestCase):
    def test_assertion_counts(self):
        self.assertEqual(len(FUNCTIONAL_CHECKS), 12)
        self.assertEqual(len(REGRESSION_CHECKS), 6)
        names = [name for name, _ in FUNCTIONAL_CHECKS + REGRESSION_CHECKS]
        self.assertEqual(len(names), len(set(names)))
        for name in names:
            self.assertRegex(name, r"^verifier/[a-z_]+\.py::test_[a-z0-9_]+$")

    def test_unbounded_full_scan_detection(self):
        self.assertTrue(_is_unbounded_full_scan("SELECT * FROM orders"))
        self.assertFalse(_is_unbounded_full_scan("SELECT * FROM orders WHERE status = ?"))
        self.assertFalse(_is_unbounded_full_scan("SELECT * FROM orders ORDER BY created_at DESC LIMIT ?"))
        self.assertFalse(_is_unbounded_full_scan("SELECT COUNT(*) AS c FROM orders o"))
        self.assertTrue(_is_bare_orders_count("SELECT COUNT(*) AS c FROM orders o"))
        self.assertFalse(_is_bare_orders_count("SELECT COUNT(*) AS c FROM orders o WHERE o.status = ?"))


if __name__ == "__main__":
    unittest.main()
