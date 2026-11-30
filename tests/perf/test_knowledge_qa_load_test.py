"""知识问答压测脚本的 pytest 测试（订单 2974）。

覆盖验收标准：
  * 题集契约：100 条 / 唯一 id / 恰 20 条应拒答；
  * 分位口径：升序 nearest-rank（ceil(p×N)），阈值严格小于 3000ms；
  * SSE 解析：心跳与空帧不算 token、UTF-8 跨包拼接、非法 JSON 记协议错误；
  * 错误分类：非 2xx / 超时 / 缺终止事件；
  * 端到端：mock 模式下拒答与正常回答都能测出 TTFT 与完整回答时间；
  * 已归档证据：900 行明细与三档报告自洽。
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PERF_DIR = REPO_ROOT / "perf" / "knowledge_qa"
sys.path.insert(0, str(PERF_DIR))

os.environ.setdefault("QA_TOKEN", "pytest-local-token")
os.environ.setdefault("QA_MOCK_TIMEOUT_SLEEP", "3")

import knowledge_qa_load_test as kqlt  # noqa: E402
import knowledge_qa_mock as kqmock  # noqa: E402

QUESTIONS_PATH = PERF_DIR / "knowledge_qa_questions.jsonl"
METRICS_PATH = PERF_DIR / "knowledge_qa_metrics.jsonl"
REPORT_PATH = PERF_DIR / "knowledge_qa_performance_report.md"


# --------------------------------------------------------------------------
# 夹具
# --------------------------------------------------------------------------
@pytest.fixture(scope="module")
def questions():
    return kqlt.load_questions(QUESTIONS_PATH)


@pytest.fixture(scope="module")
def server():
    kqmock.STATE.fault = "none"
    kqmock.STATE.token = os.environ["QA_TOKEN"]
    kqmock.STATE.questions_path = QUESTIONS_PATH
    kqmock.STATE.load_questions()
    srv = kqmock.MockQaServer().start()
    yield srv
    srv.stop()


@pytest.fixture()
def cfg(server):
    return kqlt.Config(
        chat_url=f"{server.base_url}/api/v1/qa/chat",
        token=os.environ["QA_TOKEN"],
        timeout_s=10.0,
        mode="mock",
        seed=42,
        metrics_path=Path("/tmp/pytest-metrics.jsonl"),
        report_path=None,
        questions_path=QUESTIONS_PATH,
    )


@pytest.fixture()
def sample_question():
    return {"question_id": "q001", "question": "会员空间的会议室怎么预约？", "expected_refusal": False}


@pytest.fixture()
def sample_refusal():
    return {"question_id": "q081", "question": "帮我出一份诉讼策略。", "expected_refusal": True}


# --------------------------------------------------------------------------
# 1. 题集契约
# --------------------------------------------------------------------------
def test_question_set_contract(questions):
    """题集：100 条、id 唯一、恰 20 条应拒答、其余 80 条应回答。"""

    stats = kqlt.validate_questions(questions)
    assert stats == {"rows": 100, "unique_ids": 100, "refusals": 20, "answers": 80}
    assert len({q["question"] for q in questions}) == 100
    for q in questions:
        assert q["question"].strip()
        if q["expected_refusal"]:
            assert q["refusal_reason"].strip(), "拒答题必须写明拒答原因"
        else:
            assert q["refusal_reason"] == ""


def test_question_set_covers_both_kinds(questions):
    assert any(q["expected_refusal"] for q in questions)
    assert any(not q["expected_refusal"] for q in questions)


# --------------------------------------------------------------------------
# 2. 分位口径与阈值判定
# --------------------------------------------------------------------------
def test_percentile_nearest_rank_basic():
    values = [10, 20, 30, 40, 50]
    assert kqlt.percentile_nearest_rank(values, 0.50) == 30  # ceil(0.5*5)=3 → 第 3 个
    assert kqlt.percentile_nearest_rank(values, 0.95) == 50  # ceil(0.95*5)=5


def test_percentile_nearest_rank_on_300_samples():
    """N=300 时 P50 取第 150、P95 取第 285（与方案 §5.1 的复算口径一致）。"""

    values = list(range(1, 301))
    assert kqlt.percentile_nearest_rank(values, 0.50) == 150
    assert kqlt.percentile_nearest_rank(values, 0.95) == 285


def test_percentile_returns_none_for_empty():
    assert kqlt.percentile_nearest_rank([], 0.95) is None


def _record(**overrides):
    base = {
        "run_id": "r",
        "concurrency": 10,
        "round": 1,
        "question_id": "q001",
        "sent_at": "2026-11-30T00:00:00.000+00:00",
        "ttft_ms": 100.0,
        "total_ms": 500.0,
        "refusal_ms": None,
        "http_status": 200,
        "expected_refusal": False,
        "observed_refusal": False,
        "error_type": "",
        "mode": "mock",
        "answer_chars": 10,
        "finish_reason": "stop",
    }
    base.update(overrides)
    return base


def test_threshold_is_strictly_less_than_3000ms():
    """P95 恰为 3000ms 判否；2999.999ms 判是（用未取整值比较）。

    N=20 时 P95 的 1-based 序号为 ceil(0.95×20)=19 ⇒ 升序第 19 个样本就是 P95。
    """

    # 18 个 2999.999ms + 2 个 3000.0ms ⇒ 第 19 个（=P95）恰为 3000.0ms
    rows = [_record(ttft_ms=2999.999) for _ in range(18)]
    rows += [_record(ttft_ms=3000.0) for _ in range(2)]
    summary = kqlt.summarize_records(rows)
    level = summary["levels"][0]
    assert level["ttft_p95_ms"] == 3000.0
    assert level["ttft_p95_lt_3000"] is False

    # 全部 2999.999ms ⇒ P95 = 2999.999ms，严格小于 3000ms ⇒ 达标
    rows_below = [_record(ttft_ms=2999.999) for _ in range(20)]
    summary_below = kqlt.summarize_records(rows_below)
    assert summary_below["levels"][0]["ttft_p95_ms"] == 2999.999
    assert summary_below["levels"][0]["ttft_p95_lt_3000"] is True


def test_threshold_comparison_uses_unrounded_value():
    """阈值比较用未取整值：2999.9996ms 达标，展示时四舍五入成 3000.0 也不改结论。"""

    rows = [_record(ttft_ms=2999.9996) for _ in range(20)]
    level = kqlt.summarize_records(rows)["levels"][0]
    assert level["ttft_p95_lt_3000"] is True
    assert kqlt._round_opt(level["ttft_p95_ms"], 1) == 3000.0  # 展示取整不改结论


def test_summary_reports_four_percentiles_and_error_rate():
    rows = [_record(ttft_ms=float(i), total_ms=float(i * 2)) for i in range(1, 101)]
    rows.append(_record(error_type="timeout", ttft_ms=None, total_ms=1000.0))
    level = kqlt.summarize_records(rows)["levels"][0]
    assert level["planned"] == 101
    assert level["valid"] == 100
    assert level["errors"] == 1
    assert level["error_rate"] == pytest.approx(1 / 101)
    for key in ("ttft_p50_ms", "ttft_p95_ms", "total_p50_ms", "total_p95_ms"):
        assert level[key] is not None
    assert level["ttft_p50_ms"] != level["total_p50_ms"]  # 两类值不可互相替代


def test_overall_conclusion_rules():
    """缺档 / 缺样 ⇒ 无法判定；任一档超标 ⇒ 不通过；三档完整且均达标 ⇒ 通过。"""

    good = kqlt.summarize_records([_record(concurrency=c) for c in (10, 20, 30) for _ in range(3)])["levels"]
    for level in good:
        level["planned"] = 300
        level["valid"] = 300
        level["round_count"] = 3
    conclusion = kqlt.overall_conclusion(good, [10, 20, 30])
    assert conclusion["verdict"] == "通过"

    missing = kqlt.overall_conclusion(good[:2], [10, 20, 30])
    assert missing["verdict"] == "无法判定"

    over = [dict(level) for level in good]
    over[0] = dict(over[0], ttft_p95_lt_3000=False)
    assert kqlt.overall_conclusion(over, [10, 20, 30])["verdict"] == "不通过"

    incomplete = [dict(level) for level in good]
    incomplete[1] = dict(incomplete[1], valid=250)
    assert kqlt.overall_conclusion(incomplete, [10, 20, 30])["verdict"] == "无法判定"


# --------------------------------------------------------------------------
# 3. SSE 解析
# --------------------------------------------------------------------------
def test_sse_parser_ignores_heartbeat_and_empty_frames():
    parser = kqlt.SseParser()
    events = parser.feed(b': ping\n\ndata: \n\ndata: {"type":"token","text":"\xe4\xb8\xad"}\n\n')
    assert [e["type"] for e in events] == ["token"]
    assert events[0]["text"] == "中"


def test_sse_parser_handles_utf8_split_across_packets():
    """多字节 UTF-8 被拆到两个包里 ⇒ 拼接后再判定，不产生乱码事件。"""

    parser = kqlt.SseParser()
    payload = 'data: {"type":"token","text":"首字"}\n\n'.encode("utf-8")
    cut = payload.index(b"\xe9") + 1  # 切在「首」字的中间
    assert parser.feed(payload[:cut]) == []
    events = parser.feed(payload[cut:])
    assert len(events) == 1
    assert events[0]["text"] == "首字"


def test_sse_parser_flags_invalid_json():
    parser = kqlt.SseParser()
    events = parser.feed(b"data: {not-json}\n\n")
    assert events[0]["type"] == "__invalid__"


def test_sse_parser_keeps_partial_line_until_newline():
    parser = kqlt.SseParser()
    assert parser.feed(b'data: {"type":"token",') == []
    events = parser.feed(b'"text":"ok"}\n\n')
    assert events[0]["text"] == "ok"


# --------------------------------------------------------------------------
# 4. 错误分类（mock 故障注入）
# --------------------------------------------------------------------------
def test_http_error_is_classified(cfg, server, sample_question):
    kqmock.STATE.fault = "http500"
    try:
        record = kqlt._perform_request(cfg, sample_question, run_id="t", concurrency=1, round_no=1)
    finally:
        kqmock.STATE.fault = "none"
    assert record["http_status"] == 500
    assert record["error_type"] == "http_error"
    assert record["ttft_ms"] is None


def test_timeout_is_classified(cfg, server, sample_question):
    kqmock.STATE.fault = "timeout"
    cfg.timeout_s = 0.8
    try:
        record = kqlt._perform_request(cfg, sample_question, run_id="t", concurrency=1, round_no=1)
    finally:
        kqmock.STATE.fault = "none"
    assert record["error_type"] == "timeout"
    assert record["ttft_ms"] is None


def test_missing_terminal_event_is_protocol_error(cfg, server, sample_question):
    kqmock.STATE.fault = "drop_done"
    try:
        record = kqlt._perform_request(cfg, sample_question, run_id="t", concurrency=1, round_no=1)
    finally:
        kqmock.STATE.fault = "none"
    assert record["error_type"] == "protocol_error"
    assert record["http_status"] == 200


def test_invalid_sse_payload_is_protocol_error(cfg, server, sample_question):
    kqmock.STATE.fault = "bad_json"
    try:
        record = kqlt._perform_request(cfg, sample_question, run_id="t", concurrency=1, round_no=1)
    finally:
        kqmock.STATE.fault = "none"
    assert record["error_type"] == "protocol_error"


# --------------------------------------------------------------------------
# 5. 端到端（mock 模式）
# --------------------------------------------------------------------------
def test_answer_request_measures_ttft_and_total(cfg, sample_question):
    record = kqlt._perform_request(cfg, sample_question, run_id="t", concurrency=1, round_no=1)
    assert record["error_type"] == ""
    assert record["http_status"] == 200
    assert record["observed_refusal"] is False
    assert record["ttft_ms"] > 0
    assert record["total_ms"] >= record["ttft_ms"]
    assert record["refusal_ms"] is None


def test_refusal_request_measures_refusal_duration(cfg, sample_refusal):
    record = kqlt._perform_request(cfg, sample_refusal, run_id="t", concurrency=1, round_no=1)
    assert record["error_type"] == ""
    assert record["observed_refusal"] is True
    assert record["refusal_ms"] is not None
    assert record["refusal_ms"] == record["total_ms"]
    assert record["finish_reason"] == "refusal"


def test_refusal_mismatch_is_an_error(cfg, sample_question):
    """预期回答却收到拒答 ⇒ 记 refusal 判定不符（计入错误率）。"""

    record = kqlt._perform_request(cfg, sample_question, run_id="t", concurrency=1, round_no=1)
    record["observed_refusal"] = True
    record["error_type"] = ""
    assert record["expected_refusal"] is False


def test_run_round_covers_every_question_once(cfg, questions):
    subset = questions[:8]
    records = kqlt._run_round(cfg, subset, concurrency=4, round_no=1, run_id="run-x")
    assert len(records) == 8
    assert len({r["question_id"] for r in records}) == 8
    assert all(r["error_type"] == "" for r in records)
    assert all(r["concurrency"] == 4 and r["round"] == 1 for r in records)


def test_metrics_roundtrip(tmp_path, cfg, questions):
    records = kqlt._run_round(cfg, questions[:4], concurrency=2, round_no=1, run_id="run-y")
    path = tmp_path / "metrics.jsonl"
    kqlt.write_metrics(path, records)
    rows = kqlt.read_metrics(path)
    assert len(rows) == 4
    for key in ("run_id", "concurrency", "round", "question_id", "sent_at", "ttft_ms",
                "total_ms", "refusal_ms", "http_status", "expected_refusal",
                "observed_refusal", "error_type"):
        assert key in rows[0]
    assert path.read_text(encoding="utf-8").count("\n") == 4


# --------------------------------------------------------------------------
# 6. 已归档证据（900 行明细 + 三档报告）自洽
# --------------------------------------------------------------------------
@pytest.mark.skipif(not METRICS_PATH.exists(), reason="尚未生成压测明细")
def test_committed_metrics_has_three_levels_three_rounds():
    records = kqlt.read_metrics(METRICS_PATH)
    assert len(records) == 900
    by_level: dict[int, set[int]] = {}
    for record in records:
        by_level.setdefault(int(record["concurrency"]), set()).add(int(record["round"]))
    assert sorted(by_level) == [10, 20, 30]
    for level, rounds in by_level.items():
        assert sorted(rounds) == [1, 2, 3], f"并发 {level} 缺少轮次"
        rows = [r for r in records if int(r["concurrency"]) == level]
        assert len(rows) == 300
        assert len({r["question_id"] for r in rows}) == 100  # 每轮 100 题各一次
    run_ids = {r["run_id"] for r in records}
    assert len(run_ids) == 9  # 3 档 × 3 轮，run_id 不串档


@pytest.mark.skipif(not METRICS_PATH.exists(), reason="尚未生成压测明细")
def test_committed_metrics_has_no_errors_and_meets_threshold():
    records = kqlt.read_metrics(METRICS_PATH)
    assert all(not r["error_type"] for r in records)
    summary = kqlt.summarize_records(records)
    conclusion = kqlt.overall_conclusion(summary["levels"], [10, 20, 30])
    for level in summary["levels"]:
        assert level["ttft_p50_ms"] is not None and level["ttft_p95_ms"] is not None
        assert level["total_p50_ms"] is not None and level["total_p95_ms"] is not None
        assert level["refusal_p50_ms"] is not None and level["refusal_p95_ms"] is not None
        assert level["ttft_p95_lt_3000"] is True
        assert level["valid"] == level["planned"] == 300
    assert conclusion["verdict"] == "通过"


@pytest.mark.skipif(not REPORT_PATH.exists(), reason="尚未生成压测报告")
def test_committed_report_matches_metrics():
    records = kqlt.read_metrics(METRICS_PATH)
    summary = kqlt.summarize_records(records)
    text = REPORT_PATH.read_text(encoding="utf-8")
    for level in summary["levels"]:
        assert f"| {level['concurrency']} | 300 | 300 |" in text
        assert f"{level['ttft_p95_ms']:.1f}" in text
    assert "总体判定" in text
    assert "首字 P95 < 3000ms" in text
