#!/usr/bin/env python3
"""连接池压测与调优对比（订单 #2982）。

口径（与投标方案一致，**基线与调优两轮完全相同**）：

- **同机、同数据、同脚本**：同一台机器、同一份固定种子的虚构数据、同一个脚本；
- **150 并发闭环用户**（含第 150 个请求）：每个用户发一个、等它回来再发下一个；
- **请求比例固定 80% 读 / 20% 写**（无脱敏现网值 ⇒ 固定比例，两轮不得改）；
- **预热 2 分钟，正式 3 轮 × 10 分钟**（可用命令行参数缩短，用于冒烟）；
- **P95**：请求发出到完整收包的耗时，nearest-rank `k = ceil(0.95 × n)`，
  升序取第 k 项（1 起算）；n = 0 记 N/A；
- **HTTP ≥ 400、传输错误、超时**都计入耗时与错误率；客户端校验失败剔除；
- **连接等待**：SQLAlchemy checkout 到取到连接（毫秒），由服务端在响应头回传
  （`X-DB-Wait-Ms`）⇒ 只统计**成功 checkout**，池超时单列并计失败；
- **每轮先算均值/P95/最大值，三轮取中位数**（排序取第 2 个）；
- **错误率** = 失败请求数 ÷ 发起请求数；**降幅** = (调优后 − 调优前) ÷ 调优前。

用法：

    # 跑一轮基线
    python scripts/run_benchmark.py --env-file config/baseline.env --scenario baseline \
        --concurrency 150 --warmup 120 --rounds 3 --duration 600 --output data/benchmark_results.csv

    # 追加一轮调优（--append）
    python scripts/run_benchmark.py --env-file config/tuned.env --scenario tuned ... --append

    # 汇总对比
    python scripts/run_benchmark.py --summarize --input data/benchmark_results.csv \
        --output data/comparison.csv

    # 只看生效配置
    python scripts/run_benchmark.py --show-config --env-file config/tuned.env
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import math
import os
import random
import signal
import subprocess
import sys
import threading
import time
from array import array
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import aiohttp  # noqa: E402
import httpx  # noqa: E402
from sqlalchemy import text  # noqa: E402

from bench_app.settings import LabSettings, load_settings, parse_env_file  # noqa: E402

CSV_COLUMNS = [
    "scenario",
    "round",
    "concurrency",
    "samples",
    "errors",
    "p95_ms",
    "wait_mean_ms",
    "wait_p95_ms",
    "wait_max_ms",
    "error_rate",
    "queue_wait_mean_ms",
    "queue_wait_p95_ms",
    "pg_conn_peak",
    "pg_max_connections",
    "pool_size",
    "max_overflow",
    "pool_timeout_seconds",
    "pool_recycle_seconds",
    "api_workers",
    "started_at",
]

COMPARISON_METRICS = [
    ("p95_ms", "请求 P95（发请求→完整收包）", "lower"),
    ("wait_mean_ms", "连接等待均值（checkout→取到连接）", "lower"),
    ("wait_p95_ms", "连接等待 P95", "lower"),
    ("wait_max_ms", "连接等待最大值", "lower"),
    ("error_rate", "错误率（失败数÷发起数）", "lower"),
]

PG_SHOW_PARAMS = ("max_connections", "shared_buffers", "work_mem")


# --------------------------------------------------------------------------
# 统计口径（复算口径①/②）
# --------------------------------------------------------------------------
def percentile_nearest_rank(values: list[float] | array, quantile: float) -> float | None:
    """nearest-rank：升序取第 `ceil(quantile × n)` 项（1 起算）；n=0 ⇒ None。"""
    n = len(values)
    if n == 0:
        return None
    ordered = sorted(values)
    k = math.ceil(quantile * n)
    k = max(1, min(k, n))
    return float(ordered[k - 1])


def mean(values: list[float] | array) -> float | None:
    if len(values) == 0:
        return None
    return sum(values) / len(values)


def median_of_rounds(values: list[float]) -> float | None:
    """三轮 ⇒ 排序取第 2 个（复算口径②）。

    ⚠️ 某轮为 N/A 时该轮不参与；剩偶数个时取排序后的**偏大**那个。
    """
    clean = [value for value in values if value is not None]
    if not clean:
        return None
    ordered = sorted(clean)
    return float(ordered[len(ordered) // 2])


def format_ms(value: float | None) -> str:
    return "N/A" if value is None else f"{value:.3f}"


# --------------------------------------------------------------------------
# 压测负载
# --------------------------------------------------------------------------
@dataclass
class RoundResult:
    scenario: str
    round_no: int
    concurrency: int
    samples: int
    errors: int
    p95_ms: float | None
    wait_mean_ms: float | None
    wait_p95_ms: float | None
    wait_max_ms: float | None
    error_rate: float
    queue_wait_mean_ms: float | None
    queue_wait_p95_ms: float | None
    pg_conn_peak: int
    pg_max_connections: int
    started_at: str


class PgSampler:
    """每秒采一次 `pg_stat_activity`，记录**数据库连接数峰值**。"""

    def __init__(self, settings: LabSettings) -> None:
        self._settings = settings
        self._engine = None
        self._stop = False
        self.peak = 0
        self.max_connections = 0

    def start(self) -> None:
        from sqlalchemy import create_engine
        from sqlalchemy.pool import NullPool

        self._engine = create_engine(
            self._settings.database_url, poolclass=NullPool, future=True
        )
        with self._engine.connect() as connection:
            self.max_connections = int(
                connection.execute(text("SHOW max_connections")).scalar_one()
            )
        self._stop = False
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop:
            try:
                with self._engine.connect() as connection:
                    count = int(
                        connection.execute(
                            text(
                                "SELECT count(*) FROM pg_stat_activity "
                                "WHERE datname = current_database()"
                            )
                        ).scalar_one()
                    )
                self.peak = max(self.peak, count)
            except Exception:  # noqa: BLE001 —— 采样失败不打断压测
                pass
            time.sleep(1.0)

    def stop(self) -> None:
        self._stop = True
        if getattr(self, "_thread", None) is not None:
            self._thread.join(timeout=3)
        if self._engine is not None:
            self._engine.dispose()


async def _one_user(
    session,
    base_url: str,
    deadline: float,
    ratio: float,
    rng: random.Random,
    record_ids: list[str],
    tenant_ids: list[str],
    latencies: array,
    waits: array,
    queue_waits: array,
    counters: dict[str, int],
) -> None:
    """一个闭环用户：发一个请求 → 等它完整回来 → 再发下一个。"""
    while time.perf_counter() < deadline:
        is_read = rng.random() < ratio
        if is_read:
            if rng.random() < 0.5:
                url = f"{base_url}/api/lab/tenants/{rng.choice(tenant_ids)}"
            else:
                url = f"{base_url}/api/lab/records?tenant_id={rng.choice(tenant_ids)}&limit=20"
            method = "GET"
        else:
            url = f"{base_url}/api/lab/records/{rng.choice(record_ids)}/touch"
            method = "POST"

        started = time.perf_counter()
        counters["issued"] += 1
        try:
            async with session.request(method, url) as response:
                await response.read()
                elapsed_ms = (time.perf_counter() - started) * 1000.0
                latencies.append(elapsed_ms)
                if response.status >= 400:
                    counters["errors"] += 1
                    continue
                wait_header = response.headers.get("X-DB-Wait-Ms")
                if wait_header is not None:
                    waits.append(float(wait_header))
                    queue_header = response.headers.get("X-DB-Queue-Wait-Ms")
                    if queue_header is not None:
                        queue_waits.append(float(queue_header))
        except Exception:  # noqa: BLE001 —— 传输错误/超时都计入耗时与错误率
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            latencies.append(elapsed_ms)
            counters["errors"] += 1


async def run_phase(
    base_urls: list[str],
    concurrency: int,
    duration_seconds: float,
    ratio: float,
    record_ids: list[str],
    tenant_ids: list[str],
    seed: int,
) -> tuple[array, array, array, dict[str, int]]:
    """跑一轮负载：**闭环**、并发用户数 = concurrency。

    ⚠️ **用户到 API 进程的分配是确定性的**（用户序号取模）⇒ 两轮完全一致。
    """
    latencies: array = array("d")
    waits: array = array("d")
    queue_waits: array = array("d")
    counters = {"issued": 0, "errors": 0}

    connector = aiohttp.TCPConnector(limit=concurrency, limit_per_host=concurrency)
    timeout = aiohttp.ClientTimeout(total=60.0, connect=10.0)
    deadline = time.perf_counter() + duration_seconds
    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        tasks = [
            asyncio.create_task(
                _one_user(
                    session,
                    base_urls[index % len(base_urls)],
                    deadline,
                    ratio,
                    random.Random(seed * 1_000_003 + index),
                    record_ids,
                    tenant_ids,
                    latencies,
                    waits,
                    queue_waits,
                    counters,
                )
            )
            for index in range(concurrency)
        ]
        await asyncio.gather(*tasks)
    return latencies, waits, queue_waits, counters


# --------------------------------------------------------------------------
# 服务进程
# --------------------------------------------------------------------------
class BenchServer:
    """起/停压测用的 API 进程（**每个进程一套连接池**）。

    ⚠️ **为什么不用 `uvicorn --workers N`（共享监听端口）**：
    共享端口时，内核按连接四元组把连接哈希到某个 worker ⇒ 150 个长连接会
    **不均匀地**落到 4 个 worker 上（实测 55/23/10/8）⇒
    ① 每个 worker 的并发用户数不可控；② **两轮跑出来的分布可能不同**
    ⇒ 「同机、同数据、同脚本」的对比就不成立。
    ⇒ ⇒ 改成**每个 API 进程监听自己的端口**（base_port + i）⇒ 压测客户端
    按 **用户序号取模**把用户**确定性地**均分到各进程 ⇒ 两轮分布完全一致。
    """

    def __init__(self, settings: LabSettings, env_file: str | Path, log_path: Path) -> None:
        self._settings = settings
        self._env_file = env_file
        self._log_path = log_path
        self._processes: list[subprocess.Popen] = []
        self._log_handles: list[Any] = []

    @property
    def base_urls(self) -> list[str]:
        return [
            f"http://{self._settings.host}:{self._settings.port + index}"
            for index in range(self._settings.api_workers)
        ]

    def start(self) -> None:
        file_values = parse_env_file(self._env_file)
        env = {**os.environ, **file_values}
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        self._log_path.parent.mkdir(parents=True, exist_ok=True)
        for index in range(self._settings.api_workers):
            handle = self._log_path.open("a", encoding="utf-8")
            self._log_handles.append(handle)
            process_env = dict(env)
            process_env["BENCH_WORKER_INDEX"] = str(index)
            process_env["BENCH_WORKER_PORT"] = str(self._settings.port + index)
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "bench_app.mock_api:create_app",
                    "--factory",
                    "--host",
                    self._settings.host,
                    "--port",
                    str(self._settings.port + index),
                    "--log-level",
                    "warning",
                ],
                cwd=str(ROOT),
                env=process_env,
                stdout=handle,
                stderr=subprocess.STDOUT,
            )
            self._processes.append(process)
        self._wait_healthy()

    def _wait_healthy(self, timeout_seconds: float = 120.0) -> None:
        deadline = time.monotonic() + timeout_seconds
        for base_url in self.base_urls:
            url = f"{base_url}/healthz"
            while time.monotonic() < deadline:
                dead = [p for p in self._processes if p.poll() is not None]
                if dead:
                    raise RuntimeError(
                        f"压测服务启动失败（退出码 {dead[0].returncode}）"
                        f"⇒ 日志见 {self._log_path}"
                    )
                try:
                    response = httpx.get(url, timeout=2.0)
                    if response.status_code == 200:
                        break
                except Exception:  # noqa: BLE001 —— 还没起来，继续等
                    pass
                time.sleep(0.5)
            else:
                raise RuntimeError(
                    f"压测服务 {base_url} 在 {timeout_seconds}s 内没有就绪 ⇒ 日志见 {self._log_path}"
                )

    def stop(self) -> None:
        for process in self._processes:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
        for process in self._processes:
            try:
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)
        for handle in self._log_handles:
            handle.close()


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------
def pg_show_values(settings: LabSettings) -> dict[str, str]:
    """读 PostgreSQL 的关键参数（证据：SHOW 输出）。"""
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool

    engine = create_engine(settings.database_url, poolclass=NullPool, future=True)
    values: dict[str, str] = {}
    try:
        with engine.connect() as connection:
            for name in PG_SHOW_PARAMS:
                values[name] = str(connection.execute(text(f"SHOW {name}")).scalar_one())
    finally:
        engine.dispose()
    return values


def fetch_ids(base_urls: list[str]) -> tuple[list[str], list[str]]:
    """取一批记录 id 与租户 id（压测客户端本地随机挑 ⇒ 客户端不查库）。"""
    record_ids: list[str] = []
    tenant_ids: list[str] = []
    with httpx.Client(timeout=30.0) as client:
        response = client.get(f"{base_urls[0]}/api/lab/record-ids", params={"limit": 2000})
        response.raise_for_status()
        record_ids = response.json()["ids"]
        response = client.get(f"{base_urls[0]}/api/lab/tenant-ids")
        response.raise_for_status()
        tenant_ids = response.json()["ids"]
    return record_ids, tenant_ids


def write_rows(rows: list[dict[str, Any]], output: Path, append: bool) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    exists = output.exists() and append
    with output.open("a" if append else "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        if not exists:
            writer.writeheader()
        for row in rows:
            writer.writerow(row)


def summarize(input_path: Path, output_path: Path) -> int:
    """把原始 CSV 汇总成「调优前 / 调优后 / 降幅 / 结论」对比表。"""
    rows = list(csv.DictReader(input_path.open(encoding="utf-8")))
    if not rows:
        raise SystemExit(f"{input_path} 里没有数据 ⇒ 先跑压测")

    scenarios = sorted({row["scenario"] for row in rows})
    baseline = "baseline" if "baseline" in scenarios else scenarios[0]
    tuned = "tuned" if "tuned" in scenarios else (scenarios[-1] if len(scenarios) > 1 else None)
    if tuned is None:
        raise SystemExit("需要 baseline 与 tuned 两个场景才能对比")

    def rounds_for(scenario: str) -> list[dict[str, str]]:
        return sorted(
            (row for row in rows if row["scenario"] == scenario),
            key=lambda row: int(row["round"]),
        )

    def metric_median(scenario: str, metric: str) -> float | None:
        values = []
        for row in rounds_for(scenario):
            raw = row.get(metric, "")
            values.append(float(raw) if raw not in ("", "N/A", None) else None)
        return median_of_rounds(values)

    comparison_rows = []
    for metric, title, _direction in COMPARISON_METRICS:
        before = metric_median(baseline, metric)
        after = metric_median(tuned, metric)
        if before is None or after is None:
            delta = None
            conclusion = f"{title}：数据不足，无法比较"
        elif before == 0:
            delta = None
            conclusion = f"{title}：基线为 0 ⇒ 降幅记 N/A"
        else:
            delta = (after - before) / before * 100.0
            if delta < 0:
                conclusion = f"{title}：调优后下降 {abs(delta):.2f}%（改善）"
            elif delta > 0:
                conclusion = f"{title}：调优后上升 {delta:.2f}%（恶化）"
            else:
                conclusion = f"{title}：调优前后持平"
        comparison_rows.append(
            {
                "metric": metric,
                "title": title,
                "baseline": format_ms(before),
                "tuned": format_ms(after),
                "delta_pct": "N/A" if delta is None else f"{delta:.2f}",
                "conclusion": conclusion,
            }
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["metric", "title", "baseline", "tuned", "delta_pct", "conclusion"]
        )
        writer.writeheader()
        for row in comparison_rows:
            writer.writerow(row)

    print(f"summarize: baseline={baseline} tuned={tuned} rounds={len(rounds_for(baseline))}/{len(rounds_for(tuned))}")
    for row in comparison_rows:
        print(
            f"  {row['metric']}: baseline={row['baseline']} tuned={row['tuned']} "
            f"delta_pct={row['delta_pct']}"
        )
    print(f"written: {output_path}")
    return 0


def show_config(settings: LabSettings) -> int:
    payload = settings.public_dict()
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    try:
        print("pg: " + json.dumps(pg_show_values(settings), ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001 —— 没连上库也要把应用侧配置打出来
        print(f"pg: <读取失败：{exc}>")
    return 0


def run_scenario(args: argparse.Namespace, settings: LabSettings) -> int:
    log_dir = Path(args.log_dir)
    log_path = log_dir / f"{args.scenario}-server.log"

    print(
        f"scenario={args.scenario} concurrency={args.concurrency} "
        f"warmup={args.warmup}s rounds={args.rounds} duration={args.duration}s"
    )
    print(f"config: {json.dumps(settings.public_dict(), ensure_ascii=False, sort_keys=True)}")
    try:
        print(f"pg: {json.dumps(pg_show_values(settings), ensure_ascii=False)}")
    except Exception as exc:  # noqa: BLE001
        print(f"pg: <读取失败：{exc}>")

    # 每一轮开始前重置数据 ⇒ 基线与调优两轮的起始数据完全一致
    print("seeding lab data ...")
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "seed_lab.py"), "--env-file", args.env_file],
        check=True,
        cwd=str(ROOT),
        stdout=sys.stdout,
        stderr=sys.stderr,
    )

    server: BenchServer | None = None
    if args.base_url:
        base_urls = [args.base_url]
    else:
        server = BenchServer(settings, args.env_file, log_path)
        try:
            server.start()
        except Exception:
            # ⚠️ **起服务失败 ⇒ 立刻把已经起来的进程收掉**（否则会留下野进程）
            server.stop()
            raise
        base_urls = server.base_urls
    print(f"server started: {base_urls} (api_workers={settings.api_workers}) log={log_path}")

    sampler = PgSampler(settings)
    sampler.start()

    rows: list[dict[str, Any]] = []
    try:
        record_ids, tenant_ids = fetch_ids(base_urls)
        print(f"ids loaded: records={len(record_ids)} tenants={len(tenant_ids)}")

        if args.warmup > 0:
            print(f"warmup {args.warmup}s ...", flush=True)
            _latencies, _waits, _queue, counters = asyncio.run(
                run_phase(
                    base_urls,
                    args.concurrency,
                    args.warmup,
                    settings.read_ratio,
                    record_ids,
                    tenant_ids,
                    settings.seed,
                )
            )
            print(
                f"warmup done: issued={counters['issued']} errors={counters['errors']} "
                "（预热数据不计入统计）"
            )

        for round_no in range(1, args.rounds + 1):
            sampler.peak = 0
            started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            print(f"round {round_no}/{args.rounds} ...", flush=True)
            latencies, waits, queue_waits, counters = asyncio.run(
                run_phase(
                    base_urls,
                    args.concurrency,
                    args.duration,
                    settings.read_ratio,
                    record_ids,
                    tenant_ids,
                    settings.seed + round_no,
                )
            )
            issued = counters["issued"]
            errors = counters["errors"]
            result = RoundResult(
                scenario=args.scenario,
                round_no=round_no,
                concurrency=args.concurrency,
                samples=issued,
                errors=errors,
                p95_ms=percentile_nearest_rank(latencies, 0.95),
                wait_mean_ms=mean(waits),
                wait_p95_ms=percentile_nearest_rank(waits, 0.95),
                wait_max_ms=max(waits) if len(waits) else None,
                error_rate=(errors / issued) if issued else 0.0,
                queue_wait_mean_ms=mean(queue_waits),
                queue_wait_p95_ms=percentile_nearest_rank(queue_waits, 0.95),
                pg_conn_peak=sampler.peak,
                pg_max_connections=sampler.max_connections,
                started_at=started_at,
            )
            row = {
                "scenario": result.scenario,
                "round": result.round_no,
                "concurrency": result.concurrency,
                "samples": result.samples,
                "errors": result.errors,
                "p95_ms": format_ms(result.p95_ms),
                "wait_mean_ms": format_ms(result.wait_mean_ms),
                "wait_p95_ms": format_ms(result.wait_p95_ms),
                "wait_max_ms": format_ms(result.wait_max_ms),
                "error_rate": f"{result.error_rate:.6f}",
                "queue_wait_mean_ms": format_ms(result.queue_wait_mean_ms),
                "queue_wait_p95_ms": format_ms(result.queue_wait_p95_ms),
                "pg_conn_peak": result.pg_conn_peak,
                "pg_max_connections": result.pg_max_connections,
                "pool_size": settings.pool.pool_size,
                "max_overflow": settings.pool.max_overflow,
                "pool_timeout_seconds": settings.pool.pool_timeout_seconds,
                "pool_recycle_seconds": settings.pool.pool_recycle_seconds,
                "api_workers": settings.api_workers,
                "started_at": result.started_at,
            }
            rows.append(row)
            write_rows([row], Path(args.output), append=args.append or bool(rows[:-1]))
            print(
                f"round {round_no}: samples={result.samples} errors={result.errors} "
                f"p95_ms={format_ms(result.p95_ms)} wait_mean_ms={format_ms(result.wait_mean_ms)} "
                f"wait_p95_ms={format_ms(result.wait_p95_ms)} wait_max_ms={format_ms(result.wait_max_ms)} "
                f"error_rate={result.error_rate:.6f} pg_conn_peak={result.pg_conn_peak}"
            )
    finally:
        sampler.stop()
        if server is not None:
            server.stop()
    print(f"written: {args.output}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="连接池压测与调优对比（订单 #2982）")
    parser.add_argument("--env-file", help="env 配置文件路径")
    parser.add_argument("--scenario", help="场景名（baseline / tuned）")
    parser.add_argument("--concurrency", type=int, default=150, help="闭环并发用户数")
    parser.add_argument("--warmup", type=int, default=120, help="预热秒数")
    parser.add_argument("--rounds", type=int, default=3, help="正式轮次")
    parser.add_argument("--duration", type=int, default=600, help="每轮秒数")
    parser.add_argument("--output", default="data/benchmark_results.csv", help="原始结果 CSV")
    parser.add_argument("--append", action="store_true", help="追加写入原始结果 CSV")
    parser.add_argument("--base-url", help="压测服务地址（给了就不自己起服务）")
    parser.add_argument("--log-dir", default="data/logs", help="服务日志目录")
    parser.add_argument("--summarize", action="store_true", help="汇总对比 CSV")
    parser.add_argument("--input", help="汇总用的原始结果 CSV")
    parser.add_argument("--show-config", action="store_true", help="打印生效配置")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.summarize:
        if not args.input:
            raise SystemExit("--summarize 需要 --input")
        return summarize(Path(args.input), Path(args.output))

    if not args.env_file:
        raise SystemExit("需要 --env-file")
    settings = load_settings(args.env_file)

    if args.show_config:
        return show_config(settings)

    if not args.scenario:
        raise SystemExit("需要 --scenario")
    return run_scenario(args, settings)


if __name__ == "__main__":
    raise SystemExit(main())
