#!/usr/bin/env python3
"""知识问答流式压测脚本（首字时间 / 完整回答时间 / 拒答响应时间）。

用法::

    # 跑三档并发、每档 3 轮，输出逐请求明细与三档结果报告
    QA_TOKEN='<测试环境令牌>' QA_GATEWAY_URL='<测试地址>' QA_KB_MODE='real' \\
    QA_TIMEOUT_MS=30000 python3 knowledge_qa_load_test.py \\
        --questions knowledge_qa_questions.jsonl \\
        --concurrency 10,20,30 --rounds 3 --seed 42 \\
        --metrics knowledge_qa_metrics.jsonl \\
        --report knowledge_qa_performance_report.md

    # 只根据已有的逐请求明细复算汇总（与报告逐字段对照用）
    python3 knowledge_qa_load_test.py --summarize knowledge_qa_metrics.jsonl

统计口径（与投标方案 §3 一致）：
  * 单调时钟在**发送前**起表；TTFT = 收到第一个**非空文本 token**；
    total_ms = 收到终止事件且正文读完（EOF）；refusal_ms = 仅对「预期且实际拒答」
    的请求计至正文读完。
  * SSE 的元数据、心跳（": ..."）、空帧都不算 token；UTF-8 跨包拼接后再判定。
  * P50 / P95 用**升序 nearest-rank**：1-based 序号 `ceil(p×N)`（N=300 ⇒ P50 第 150、P95 第 285）。
  * 阈值判定用未取整值：**TTFT P95 < 3000ms 严格小于**，等于 3000ms 判否。
  * 错误（失败轮）不自动重试、不借用别轮数据；延迟分位数只计成功响应，
    同时列出「有效样本 / 计划样本」，缺样不得宣称达标。

依赖：仅标准库（Python 3.11+）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import random
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator, Optional, Sequence

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_QUESTIONS = SCRIPT_DIR / "knowledge_qa_questions.jsonl"
DEFAULT_METRICS = SCRIPT_DIR / "knowledge_qa_metrics.jsonl"
DEFAULT_REPORT = SCRIPT_DIR / "knowledge_qa_performance_report.md"

METRIC_FIELDS = [
    "run_id",
    "concurrency",
    "round",
    "question_id",
    "sent_at",
    "ttft_ms",
    "total_ms",
    "refusal_ms",
    "http_status",
    "expected_refusal",
    "observed_refusal",
    "error_type",
    # 附加列（便于复核，不改变上面的口径列）
    "mode",
    "answer_chars",
    "finish_reason",
]

TTFT_THRESHOLD_MS = 3000.0


# --------------------------------------------------------------------------
# 题集
# --------------------------------------------------------------------------
def load_questions(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:  # pragma: no cover - 题集是交付物，出错即人工修
                raise SystemExit(f"题集第 {lineno} 行不是合法 JSON: {exc}") from exc
            for key in ("question_id", "question", "expected_refusal"):
                if key not in row:
                    raise SystemExit(f"题集第 {lineno} 行缺少字段 {key}")
            row["expected_refusal"] = bool(row["expected_refusal"])
            rows.append(row)
    return rows


def validate_questions(rows: Sequence[dict[str, Any]]) -> dict[str, int]:
    ids = [str(r["question_id"]) for r in rows]
    unique = len(set(ids))
    refusals = sum(1 for r in rows if r["expected_refusal"])
    if unique != len(ids):
        raise SystemExit(f"题集 question_id 不唯一：{len(ids)} 行 / {unique} 个唯一 id")
    return {
        "rows": len(rows),
        "unique_ids": unique,
        "refusals": refusals,
        "answers": len(rows) - refusals,
    }


# --------------------------------------------------------------------------
# 统计
# --------------------------------------------------------------------------
def percentile_nearest_rank(values: Iterable[float], p: float) -> Optional[float]:
    """升序 nearest-rank 分位数：1-based 序号 ceil(p×N)。"""

    data = sorted(float(v) for v in values)
    if not data:
        return None
    rank = math.ceil(p * len(data))
    rank = max(1, min(rank, len(data)))
    return data[rank - 1]


def _round_opt(value: Optional[float], digits: int = 3) -> Optional[float]:
    return None if value is None else round(float(value), digits)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


# --------------------------------------------------------------------------
# SSE 解析
# --------------------------------------------------------------------------
class SseParser:
    """增量 SSE 解析器。

    * 只在**收到完整一行**（以 \\n 结尾）后才解析 ⇒ UTF-8 多字节字符被拆到
      两个网络包里也不会解析出乱码；
    * 注释行（``: ping``，SSE 心跳）与空行被忽略；
    * ``data:`` 后的 JSON 解析失败会产出 ``{"type": "__invalid__"}``，由上层
      记为协议错误。
    """

    def __init__(self) -> None:
        self._buffer = b""

    def feed(self, chunk: bytes) -> list[dict[str, Any]]:
        self._buffer += chunk
        events: list[dict[str, Any]] = []
        while True:
            idx = self._buffer.find(b"\n")
            if idx < 0:
                break
            raw_line = self._buffer[:idx]
            self._buffer = self._buffer[idx + 1 :]
            line = raw_line.rstrip(b"\r")
            if not line or line.startswith(b":"):
                continue
            if not line.startswith(b"data:"):
                continue
            payload = line[5:].strip()
            if not payload:
                continue
            try:
                event = json.loads(payload.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                events.append({"type": "__invalid__", "raw": payload.decode("utf-8", "replace")})
                continue
            if isinstance(event, dict):
                events.append(event)
            else:
                events.append({"type": "__invalid__", "raw": payload.decode("utf-8", "replace")})
        return events

    def close(self) -> list[dict[str, Any]]:
        """流结束时冲刷残留（没有换行符的半行也按协议丢弃）。"""

        self._buffer = b""
        return []


# --------------------------------------------------------------------------
# 配置
# --------------------------------------------------------------------------
@dataclass
class Config:
    chat_url: str
    token: str
    timeout_s: float
    mode: str
    seed: int
    metrics_path: Path
    report_path: Optional[Path]
    questions_path: Path
    site_id: str = "site-fict-001"

    @property
    def is_mock(self) -> bool:
        return self.mode == "mock"


def build_config(args: argparse.Namespace) -> Config:
    mode = (os.environ.get("QA_KB_MODE") or "").strip().lower()
    gateway = (os.environ.get("QA_GATEWAY_URL") or "").strip()
    token = (os.environ.get("QA_TOKEN") or "").strip()
    timeout_ms = int(os.environ.get("QA_TIMEOUT_MS") or "30000")
    chat_path = (os.environ.get("QA_CHAT_PATH") or "/api/v1/qa/chat").strip()

    if not mode:
        mode = "real" if gateway else "mock"
    if mode == "real" and not gateway:
        raise SystemExit("QA_KB_MODE=real 时必须设置 QA_GATEWAY_URL")
    if mode == "mock" and not token:
        token = "mock-token-local-only"

    base = gateway.rstrip("/") if gateway else ""
    chat_url = f"{base}{chat_path}" if base else chat_path

    return Config(
        chat_url=chat_url,
        token=token,
        timeout_s=timeout_ms / 1000.0,
        mode=mode,
        seed=args.seed,
        metrics_path=Path(args.metrics),
        report_path=Path(args.report) if args.report else None,
        questions_path=Path(args.questions),
    )


# --------------------------------------------------------------------------
# 单次请求
# --------------------------------------------------------------------------
def _perform_request(
    cfg: Config,
    question: dict[str, Any],
    *,
    run_id: str,
    concurrency: int,
    round_no: int,
) -> dict[str, Any]:
    payload = {
        "question_id": question["question_id"],
        "question": question["question"],
        "stream": True,
        "site_id": cfg.site_id,
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "Accept": "text/event-stream",
        "Authorization": f"Bearer {cfg.token}",
        "User-Agent": "knowledge-qa-load-test/1.0",
    }
    req = urllib.request.Request(cfg.chat_url, data=body, headers=headers, method="POST")

    sent_at = datetime.now(timezone.utc)
    t0 = time.monotonic()
    record: dict[str, Any] = {
        "run_id": run_id,
        "concurrency": concurrency,
        "round": round_no,
        "question_id": question["question_id"],
        "sent_at": sent_at.isoformat(timespec="milliseconds"),
        "ttft_ms": None,
        "total_ms": None,
        "refusal_ms": None,
        "http_status": 0,
        "expected_refusal": bool(question["expected_refusal"]),
        "observed_refusal": False,
        "error_type": "",
        "mode": cfg.mode,
        "answer_chars": 0,
        "finish_reason": None,
    }

    saw_done = False
    saw_invalid = False
    try:
        with urllib.request.urlopen(req, timeout=cfg.timeout_s) as resp:
            record["http_status"] = int(resp.status)
            parser = SseParser()
            # read1：最多一次底层读，数据一到就返回 ⇒ 首字时间不会被
            # 「攒够 n 字节」人为拉长（read(n) 会阻塞到凑满 n 字节）。
            read_chunk = getattr(resp, "read1", None) or resp.read
            while True:
                chunk = read_chunk(4096)
                now = time.monotonic()
                if not chunk:
                    break
                for event in parser.feed(chunk):
                    etype = event.get("type")
                    if etype == "__invalid__":
                        saw_invalid = True
                        continue
                    if etype in ("token", "refusal"):
                        text = event.get("text") or ""
                        record["answer_chars"] += len(text)
                        if etype == "refusal":
                            record["observed_refusal"] = True
                        if record["ttft_ms"] is None and text.strip():
                            record["ttft_ms"] = round((now - t0) * 1000.0, 3)
                    elif etype == "done":
                        saw_done = True
                        record["finish_reason"] = event.get("finish_reason")
                    elif etype in ("meta", "citation"):
                        continue
            parser.close()
            record["total_ms"] = round((time.monotonic() - t0) * 1000.0, 3)
    except urllib.error.HTTPError as exc:
        record["http_status"] = int(exc.code)
        record["total_ms"] = round((time.monotonic() - t0) * 1000.0, 3)
        record["error_type"] = "http_error"
    except (socket.timeout, TimeoutError):
        record["total_ms"] = round((time.monotonic() - t0) * 1000.0, 3)
        record["error_type"] = "timeout"
    except urllib.error.URLError as exc:
        record["total_ms"] = round((time.monotonic() - t0) * 1000.0, 3)
        reason = getattr(exc, "reason", exc)
        record["error_type"] = "timeout" if isinstance(reason, (socket.timeout, TimeoutError)) else "connection_error"
    except Exception as exc:  # 连接中断 / 响应体不完整等
        record["total_ms"] = round((time.monotonic() - t0) * 1000.0, 3)
        record["error_type"] = "stream_error"
        record["error_detail"] = f"{type(exc).__name__}: {exc}"

    if not record["error_type"]:
        if saw_invalid:
            record["error_type"] = "protocol_error"
        elif not saw_done:
            record["error_type"] = "protocol_error"
        elif record["ttft_ms"] is None:
            record["error_type"] = "protocol_error"
        elif record["expected_refusal"] and not record["observed_refusal"]:
            record["error_type"] = "refusal_mismatch"
        elif (not record["expected_refusal"]) and record["observed_refusal"]:
            record["error_type"] = "unexpected_refusal"

    if record["expected_refusal"] and record["observed_refusal"] and not record["error_type"]:
        # 拒答时长：自发送前计至正文读完
        record["refusal_ms"] = record["total_ms"]

    return record


# --------------------------------------------------------------------------
# 调度
# --------------------------------------------------------------------------
def _run_round(
    cfg: Config,
    questions: Sequence[dict[str, Any]],
    *,
    concurrency: int,
    round_no: int,
    run_id: str,
) -> list[dict[str, Any]]:
    order = list(range(len(questions)))
    random.Random(f"{cfg.seed}:{concurrency}:{round_no}").shuffle(order)

    results: list[dict[str, Any]] = []
    lock = threading.Lock()
    cursor = {"i": 0}

    def worker() -> None:
        while True:
            with lock:
                if cursor["i"] >= len(order):
                    return
                idx = order[cursor["i"]]
                cursor["i"] += 1
            record = _perform_request(
                cfg,
                questions[idx],
                run_id=run_id,
                concurrency=concurrency,
                round_no=round_no,
            )
            with lock:
                results.append(record)

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(concurrency)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    results.sort(key=lambda r: (r["sent_at"], r["question_id"]))
    return results


def _run_id(concurrency: int, round_no: int) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    return f"qa-{stamp}-c{concurrency}-r{round_no}"


# --------------------------------------------------------------------------
# 汇总
# --------------------------------------------------------------------------
def _is_valid(record: dict[str, Any]) -> bool:
    return not record.get("error_type") and record.get("ttft_ms") is not None


def summarize_records(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """按并发档汇总（planned / valid / 四个分位值 / 拒答分位值 / 阈值布尔）。"""

    by_level: dict[int, list[dict[str, Any]]] = {}
    for record in records:
        by_level.setdefault(int(record["concurrency"]), []).append(record)

    levels: list[dict[str, Any]] = []
    for concurrency in sorted(by_level):
        rows = by_level[concurrency]
        planned = len(rows)
        valid = [r for r in rows if _is_valid(r)]
        ttft = [float(r["ttft_ms"]) for r in valid]
        total = [float(r["total_ms"]) for r in valid if r.get("total_ms") is not None]
        refusal = [
            float(r["refusal_ms"])
            for r in valid
            if r.get("refusal_ms") is not None and r.get("expected_refusal") and r.get("observed_refusal")
        ]
        answer_ttft = [float(r["ttft_ms"]) for r in valid if not r.get("expected_refusal")]
        rounds = sorted({int(r["round"]) for r in rows})
        error_count = planned - len(valid)
        ttft_p95 = percentile_nearest_rank(ttft, 0.95)
        levels.append(
            {
                "concurrency": concurrency,
                "planned": planned,
                "valid": len(valid),
                "errors": error_count,
                "error_rate": round(error_count / planned, 6) if planned else 0.0,
                "rounds": rounds,
                "round_count": len(rounds),
                "ttft_p50_ms": _round_opt(percentile_nearest_rank(ttft, 0.50)),
                "ttft_p95_ms": _round_opt(ttft_p95),
                "total_p50_ms": _round_opt(percentile_nearest_rank(total, 0.50)),
                "total_p95_ms": _round_opt(percentile_nearest_rank(total, 0.95)),
                "refusal_samples": len(refusal),
                "refusal_p50_ms": _round_opt(percentile_nearest_rank(refusal, 0.50)),
                "refusal_p95_ms": _round_opt(percentile_nearest_rank(refusal, 0.95)),
                "answer_ttft_samples": len(answer_ttft),
                "answer_ttft_p50_ms": _round_opt(percentile_nearest_rank(answer_ttft, 0.50)),
                "answer_ttft_p95_ms": _round_opt(percentile_nearest_rank(answer_ttft, 0.95)),
                "ttft_p95_lt_3000": (ttft_p95 is not None and ttft_p95 < TTFT_THRESHOLD_MS),
                "error_types": _error_type_counts(rows),
            }
        )
    return {"levels": levels}


def _error_type_counts(rows: Sequence[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        etype = row.get("error_type") or ""
        if etype:
            counts[etype] = counts.get(etype, 0) + 1
    return counts


def overall_conclusion(levels: Sequence[dict[str, Any]], expected_levels: Sequence[int]) -> dict[str, Any]:
    """三档完整且每档 TTFT P95 均严格小于 3000ms 才判通过。"""

    present = {int(level["concurrency"]) for level in levels}
    missing = [c for c in expected_levels if c not in present]
    incomplete = [
        int(level["concurrency"])
        for level in levels
        if int(level["planned"]) != int(level["valid"]) or int(level["round_count"]) < 3
    ]
    over = [int(level["concurrency"]) for level in levels if not level["ttft_p95_lt_3000"]]
    passed = not missing and not incomplete and not over and len(present) == len(expected_levels)
    if over:
        verdict = "不通过"
    elif missing or incomplete:
        verdict = "无法判定"
    else:
        verdict = "通过"
    return {
        "verdict": verdict,
        "ttft_p95_lt_3000_all": not over and bool(levels),
        "missing_levels": missing,
        "incomplete_levels": incomplete,
        "over_threshold_levels": over,
    }


def _print_summary(summary: dict[str, Any], conclusion: dict[str, Any]) -> None:
    for level in summary["levels"]:
        payload = {
            "concurrency": level["concurrency"],
            "planned": level["planned"],
            "valid": level["valid"],
            "errors": level["errors"],
            "error_rate": level["error_rate"],
            "ttft_p50_ms": level["ttft_p50_ms"],
            "ttft_p95_ms": level["ttft_p95_ms"],
            "total_p50_ms": level["total_p50_ms"],
            "total_p95_ms": level["total_p95_ms"],
            "refusal_samples": level["refusal_samples"],
            "refusal_p50_ms": level["refusal_p50_ms"],
            "refusal_p95_ms": level["refusal_p95_ms"],
            "ttft_p95_lt_3000": level["ttft_p95_lt_3000"],
        }
        print(json.dumps(payload, ensure_ascii=False))
    print(json.dumps({"overall": conclusion}, ensure_ascii=False))


# --------------------------------------------------------------------------
# 明细读写
# --------------------------------------------------------------------------
def write_metrics(path: Path, records: Sequence[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for record in records:
            row = {key: record.get(key) for key in METRIC_FIELDS}
            if record.get("error_detail"):
                row["error_detail"] = record["error_detail"]
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_metrics(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


# --------------------------------------------------------------------------
# 报告
# --------------------------------------------------------------------------
def _fmt(value: Optional[float], digits: int = 1) -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f}"


def build_report(
    summary: dict[str, Any],
    conclusion: dict[str, Any],
    *,
    cfg: Config,
    questions_path: Path,
    metrics_path: Path,
    rounds: int,
    concurrency_levels: Sequence[int],
    question_stats: dict[str, int],
    records: Sequence[dict[str, Any]],
) -> str:
    lines: list[str] = []
    lines.append("# 知识问答流式压测结果报告（订单 2974）")
    lines.append("")
    lines.append(f"- 生成时间（UTC）：{datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    lines.append(f"- 运行模式：**{cfg.mode}**" + ("（本地替身：知识检索为虚构数据 + 网关时延模拟）" if cfg.is_mock else "（真实测试环境接口）"))
    lines.append(f"- 运行环境：Python {platform.python_version()} / {platform.platform()}")
    lines.append(f"- 问题集：`{questions_path.name}`（{question_stats['rows']} 条，唯一 id {question_stats['unique_ids']} 个，"
                 f"应拒答 {question_stats['refusals']} 条，应回答 {question_stats['answers']} 条）")
    lines.append(f"- 明细：`{metrics_path.name}`（{len(records)} 行）")
    lines.append(f"- 每档并发：{rounds} 轮 × {question_stats['rows']} 题 = {rounds * question_stats['rows']} 个计划样本")
    lines.append(f"- 阈值：TTFT P95 **严格小于 {TTFT_THRESHOLD_MS:.0f}ms**（等于该值判否）")
    lines.append("")
    lines.append("## 1. 复现命令")
    lines.append("")
    lines.append("```bash")
    lines.append(
        f"QA_KB_MODE={cfg.mode} QA_TIMEOUT_MS=30000 "
        f"python3 perf/knowledge_qa/knowledge_qa_load_test.py \\\n"
        f"    --questions perf/knowledge_qa/{questions_path.name} \\\n"
        f"    --concurrency {','.join(str(c) for c in concurrency_levels)} --rounds {rounds} --seed {cfg.seed} \\\n"
        f"    --metrics perf/knowledge_qa/{metrics_path.name} \\\n"
        f"    --report perf/knowledge_qa/{metrics_path.stem.replace('_metrics', '_performance_report')}.md"
    )
    lines.append("```")
    lines.append("")
    lines.append("## 2. 三档并发结果（主分位值 = 三轮合并样本）")
    lines.append("")
    lines.append(
        "| 并发档 | 计划样本 | 有效样本 | 错误率 | 首字 P50 (ms) | 首字 P95 (ms) | "
        "完整回答 P50 (ms) | 完整回答 P95 (ms) | 拒答 P50 (ms) | 拒答 P95 (ms) | 拒答样本 | 首字 P95 < 3000ms |"
    )
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for level in summary["levels"]:
        lines.append(
            "| {c} | {planned} | {valid} | {er} | {t50} | {t95} | {tt50} | {tt95} | {r50} | {r95} | {rs} | {ok} |".format(
                c=level["concurrency"],
                planned=level["planned"],
                valid=level["valid"],
                er=f"{level['error_rate'] * 100:.2f}%",
                t50=_fmt(level["ttft_p50_ms"]),
                t95=_fmt(level["ttft_p95_ms"]),
                tt50=_fmt(level["total_p50_ms"]),
                tt95=_fmt(level["total_p95_ms"]),
                r50=_fmt(level["refusal_p50_ms"]),
                r95=_fmt(level["refusal_p95_ms"]),
                rs=level["refusal_samples"],
                ok="是" if level["ttft_p95_lt_3000"] else "否",
            )
        )
    lines.append("")
    lines.append("## 3. 轮次稳定性（各轮单独统计，仅作波动参考）")
    lines.append("")
    lines.append("| 并发档 | 轮次 | 有效样本 | 首字 P50 (ms) | 首字 P95 (ms) | 完整回答 P50 (ms) | 完整回答 P95 (ms) | 错误数 |")
    lines.append("|---|---|---|---|---|---|---|---|")
    by_round: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for record in records:
        by_round.setdefault((int(record["concurrency"]), int(record["round"])), []).append(record)
    for (concurrency, round_no) in sorted(by_round):
        rows = by_round[(concurrency, round_no)]
        valid = [r for r in rows if _is_valid(r)]
        ttft = [float(r["ttft_ms"]) for r in valid]
        total = [float(r["total_ms"]) for r in valid if r.get("total_ms") is not None]
        lines.append(
            f"| {concurrency} | {round_no} | {len(valid)} | {_fmt(percentile_nearest_rank(ttft, 0.5))} | "
            f"{_fmt(percentile_nearest_rank(ttft, 0.95))} | {_fmt(percentile_nearest_rank(total, 0.5))} | "
            f"{_fmt(percentile_nearest_rank(total, 0.95))} | {len(rows) - len(valid)} |"
        )
    lines.append("")
    lines.append("## 4. 仅可回答题的首字时间（拆分参考）")
    lines.append("")
    lines.append("| 并发档 | 样本 | 首字 P50 (ms) | 首字 P95 (ms) |")
    lines.append("|---|---|---|---|")
    for level in summary["levels"]:
        lines.append(
            f"| {level['concurrency']} | {level['answer_ttft_samples']} | "
            f"{_fmt(level['answer_ttft_p50_ms'])} | {_fmt(level['answer_ttft_p95_ms'])} |"
        )
    lines.append("")
    lines.append("## 5. 错误明细")
    lines.append("")
    any_error = False
    for level in summary["levels"]:
        if level["error_types"]:
            any_error = True
            lines.append(f"- 并发 {level['concurrency']}：" + "，".join(f"{k} × {v}" for k, v in sorted(level["error_types"].items())))
    if not any_error:
        lines.append("- 三档均无错误请求（无 http_error / timeout / stream_error / protocol_error / 拒答判定不符）。")
    lines.append("")
    lines.append("## 6. 阈值结论")
    lines.append("")
    for level in summary["levels"]:
        verdict = "是（达标）" if level["ttft_p95_lt_3000"] else "否（超标）"
        lines.append(
            f"- 并发 {level['concurrency']}：首字时间 P95 = {_fmt(level['ttft_p95_ms'], 3)} ms，"
            f"是否严格小于 3000ms：**{verdict}**"
        )
    lines.append(f"- **总体判定：{conclusion['verdict']}**")
    if conclusion["missing_levels"]:
        lines.append(f"- 缺失并发档：{conclusion['missing_levels']} ⇒ 无法判定")
    if conclusion["incomplete_levels"]:
        lines.append(f"- 样本不完整的并发档：{conclusion['incomplete_levels']} ⇒ 无法判定")
    if conclusion["over_threshold_levels"]:
        lines.append(f"- 超标并发档：{conclusion['over_threshold_levels']} ⇒ 总体不通过")
    lines.append("")
    lines.append("## 7. 统计口径")
    lines.append("")
    lines.append("- TTFT：单调时钟自**发送前**起表，到收到第一个**非空文本 token**（含拒答正文的首个文本片段）为止。")
    lines.append("- 完整回答时间：自发送前起表，到收到终止事件（`type=done`）**且正文读到 EOF** 为止。")
    lines.append("- 拒答响应时间：仅对「预期拒答且实际拒答」的请求计至正文读完。")
    lines.append("- SSE 心跳（`: ping`）、`meta` / `citation` 事件、空帧都不算 token；UTF-8 跨包拼接后再判定。")
    lines.append("- 分位数：升序 nearest-rank，1-based 序号 `ceil(p×N)`；N=300 时 P50 取第 150、P95 取第 285。")
    lines.append("- 只统计成功响应（无 error_type）；错误不重试、不借用别轮数据，同时列出有效样本 / 计划样本。")
    lines.append("")
    lines.append("## 8. 数据源索引")
    lines.append("")
    lines.append("| 文件 | 说明 | sha256 |")
    lines.append("|---|---|---|")
    for path, desc in (
        (questions_path, "问题集"),
        (Path(__file__), "压测脚本"),
        (metrics_path, "逐请求明细"),
    ):
        if path.exists():
            lines.append(f"| `{path.name}` | {desc} | `{sha256_file(path)}` |")
    lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# 入口
# --------------------------------------------------------------------------
def _start_mock_if_needed(cfg: Config) -> tuple[Any, Optional[str]]:
    """mock 模式且未指定网关地址时，在进程内起一个替身服务。"""

    if not cfg.is_mock:
        return None, None
    if os.environ.get("QA_GATEWAY_URL"):
        return None, None
    os.environ.setdefault("QA_TOKEN", cfg.token)
    sys.path.insert(0, str(SCRIPT_DIR))
    import knowledge_qa_mock  # noqa: PLC0415  （延迟导入，避免 real 模式依赖 mock）

    server = knowledge_qa_mock.MockQaServer()
    server.start()
    cfg.chat_url = f"{server.base_url}/api/v1/qa/chat"
    return server, f"本地 mock 已启动：{server.base_url}"


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="知识问答流式压测")
    parser.add_argument("--questions", default=str(DEFAULT_QUESTIONS), help="问题集（jsonl）")
    parser.add_argument("--concurrency", default="10,20,30", help="并发档，逗号分隔")
    parser.add_argument("--rounds", type=int, default=3, help="每档并发跑几轮")
    parser.add_argument("--seed", type=int, default=42, help="调度随机种子")
    parser.add_argument("--metrics", default=str(DEFAULT_METRICS), help="逐请求明细输出（jsonl）")
    parser.add_argument("--report", default=str(DEFAULT_REPORT), help="结果报告输出（markdown）")
    parser.add_argument("--summarize", default=None, help="只汇总已有的明细文件")
    args = parser.parse_args(argv)

    if args.summarize:
        records = read_metrics(Path(args.summarize))
        levels = sorted({int(r["concurrency"]) for r in records})
        summary = summarize_records(records)
        conclusion = overall_conclusion(summary["levels"], levels)
        print(f"=== 汇总（来源 {Path(args.summarize).name}，共 {len(records)} 行）===")
        _print_summary(summary, conclusion)
        if args.report:
            cfg = Config(
                chat_url=os.environ.get("QA_GATEWAY_URL", ""),
                token="",
                timeout_s=0.0,
                mode=os.environ.get("QA_KB_MODE", "mock"),
                seed=args.seed,
                metrics_path=Path(args.summarize),
                report_path=Path(args.report),
                questions_path=Path(args.questions),
            )
            stats = validate_questions(load_questions(Path(args.questions)))
            Path(args.report).write_text(
                build_report(
                    summary,
                    conclusion,
                    cfg=cfg,
                    questions_path=Path(args.questions),
                    metrics_path=Path(args.summarize),
                    rounds=args.rounds,
                    concurrency_levels=levels,
                    question_stats=stats,
                    records=records,
                ),
                encoding="utf-8",
            )
            print(f"报告已写入 {args.report}")
        return 0

    concurrency_levels = [int(x) for x in str(args.concurrency).split(",") if x.strip()]
    questions = load_questions(Path(args.questions))
    stats = validate_questions(questions)
    print("=== 题集校验 ===")
    print(json.dumps(stats, ensure_ascii=False))

    cfg = build_config(args)
    server, message = _start_mock_if_needed(cfg)
    if message:
        print(message)
    print(f"=== 压测开始（mode={cfg.mode}, endpoint={cfg.chat_url}, timeout={int(cfg.timeout_s * 1000)}ms）===")

    all_records: list[dict[str, Any]] = []
    try:
        for concurrency in concurrency_levels:
            for round_no in range(1, args.rounds + 1):
                run_id = _run_id(concurrency, round_no)
                started = time.monotonic()
                records = _run_round(
                    cfg,
                    questions,
                    concurrency=concurrency,
                    round_no=round_no,
                    run_id=run_id,
                )
                elapsed = time.monotonic() - started
                valid = sum(1 for r in records if _is_valid(r))
                print(
                    f"  并发={concurrency} 轮次={round_no} run_id={run_id} "
                    f"计划={len(questions)} 有效={valid} 用时={elapsed:.1f}s"
                )
                all_records.extend(records)
    finally:
        if server is not None:
            server.stop()

    write_metrics(cfg.metrics_path, all_records)
    summary = summarize_records(all_records)
    conclusion = overall_conclusion(summary["levels"], concurrency_levels)
    print("=== 汇总 ===")
    _print_summary(summary, conclusion)
    print(f"明细已写入 {cfg.metrics_path}（{len(all_records)} 行）")

    if cfg.report_path:
        cfg.report_path.write_text(
            build_report(
                summary,
                conclusion,
                cfg=cfg,
                questions_path=cfg.questions_path,
                metrics_path=cfg.metrics_path,
                rounds=args.rounds,
                concurrency_levels=concurrency_levels,
                question_stats=stats,
                records=all_records,
            ),
            encoding="utf-8",
        )
        print(f"报告已写入 {cfg.report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
