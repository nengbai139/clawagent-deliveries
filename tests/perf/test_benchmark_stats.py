"""压测统计口径与汇总的测试（订单 #2982 · 验收标准 5.2：前后对比可复算）。"""

from __future__ import annotations

import csv
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "run_benchmark.py"


def _load_runner():
    """把 scripts/run_benchmark.py 当模块加载（它不是包，只能按路径加载）。"""
    spec = importlib.util.spec_from_file_location("run_benchmark_2982", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


runner = _load_runner()


def test_p95_用nearest_rank() -> None:
    """k = ceil(0.95 × n)，升序取第 k 项（1 起算）。"""
    values = list(range(1, 101))  # 1..100
    # ceil(0.95 × 100) = 95 ⇒ 第 95 项 = 95
    assert runner.percentile_nearest_rank(values, 0.95) == 95
    # n=20 ⇒ ceil(19) = 19 ⇒ 第 19 项
    assert runner.percentile_nearest_rank(list(range(1, 21)), 0.95) == 19
    # n=1 ⇒ 第 1 项
    assert runner.percentile_nearest_rank([42], 0.95) == 42
    # n=0 ⇒ N/A
    assert runner.percentile_nearest_rank([], 0.95) is None


def test_p95_不因乱序而变() -> None:
    values = [5, 1, 4, 2, 3, 10, 9, 8, 7, 6]
    assert runner.percentile_nearest_rank(values, 0.95) == 10
    assert runner.percentile_nearest_rank(sorted(values), 0.95) == 10


def test_三轮取中位数() -> None:
    assert runner.median_of_rounds([10.0, 20.0, 30.0]) == 20.0
    assert runner.median_of_rounds([30.0, 10.0, 20.0]) == 20.0
    # 某轮 N/A 不参与；剩偶数个时取排序后偏大的那个
    assert runner.median_of_rounds([1.0, None, 3.0]) == 3.0


def test_均值与空集() -> None:
    assert runner.mean([1.0, 3.0]) == 2.0
    assert runner.mean([]) is None


def _write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=runner.CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _row(scenario: str, round_no: int, p95: str, wait_mean: str, error_rate: str) -> dict[str, str]:
    row = {column: "" for column in runner.CSV_COLUMNS}
    row.update(
        {
            "scenario": scenario,
            "round": str(round_no),
            "concurrency": "150",
            "samples": "1000",
            "errors": "0",
            "p95_ms": p95,
            "wait_mean_ms": wait_mean,
            "wait_p95_ms": wait_mean,
            "wait_max_ms": wait_mean,
            "error_rate": error_rate,
            "pg_conn_peak": "60",
            "pg_max_connections": "100",
            "pool_size": "5",
            "max_overflow": "10",
            "pool_timeout_seconds": "30",
            "pool_recycle_seconds": "1800",
            "api_workers": "4",
        }
    )
    return row


def test_汇总产出五行对比(tmp_path: Path) -> None:
    source = tmp_path / "raw.csv"
    _write_csv(
        source,
        [
            _row("baseline", 1, "500", "200", "0.001"),
            _row("baseline", 2, "520", "220", "0.002"),
            _row("baseline", 3, "540", "240", "0.003"),
            _row("tuned", 1, "300", "100", "0.0005"),
            _row("tuned", 2, "310", "110", "0.0005"),
            _row("tuned", 3, "320", "120", "0.0005"),
        ],
    )
    target = tmp_path / "comparison.csv"
    assert runner.summarize(source, target) == 0

    rows = list(csv.DictReader(target.open(encoding="utf-8")))
    assert [row["metric"] for row in rows] == [
        "p95_ms",
        "wait_mean_ms",
        "wait_p95_ms",
        "wait_max_ms",
        "error_rate",
    ]
    # 三轮取中位数：基线 p95 = 520，调优后 = 310 ⇒ 降幅 (310-520)/520 = -40.38%
    assert rows[0]["baseline"] == "520.000"
    assert rows[0]["tuned"] == "310.000"
    assert rows[0]["delta_pct"] == "-40.38"
    assert "改善" in rows[0]["conclusion"]
    for row in rows:
        assert set(row) >= {"metric", "baseline", "tuned", "delta_pct", "conclusion"}


def test_汇总_基线为零_降幅记N_A(tmp_path: Path) -> None:
    source = tmp_path / "raw.csv"
    _write_csv(
        source,
        [
            _row("baseline", 1, "0", "0", "0"),
            _row("baseline", 2, "0", "0", "0"),
            _row("baseline", 3, "0", "0", "0"),
            _row("tuned", 1, "1", "1", "0"),
            _row("tuned", 2, "1", "1", "0"),
            _row("tuned", 3, "1", "1", "0"),
        ],
    )
    target = tmp_path / "comparison.csv"
    runner.summarize(source, target)
    rows = list(csv.DictReader(target.open(encoding="utf-8")))
    assert rows[0]["delta_pct"] == "N/A"


def test_汇总_缺场景_报错(tmp_path: Path) -> None:
    source = tmp_path / "raw.csv"
    _write_csv(source, [_row("baseline", 1, "1", "1", "0")])
    with pytest.raises(SystemExit):
        runner.summarize(source, tmp_path / "comparison.csv")
