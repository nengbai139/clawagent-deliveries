"""订单 2963 · 会员列表 k6 压测脚本的验收测试。

覆盖订单 2963 的三条验收标准：
1. 脚本覆盖 4 类请求并设置 P95 与错误率阈值；
2. 阈值不达标时 k6 以非零退出码结束（本地实跑验证：达标 ⇒ 0，不达标 ⇒ 非零）；
3. 附一次运行的结果文件（成员列表/筛选/搜索四类都有样本且达标）。
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PERF_DIR = REPO_ROOT / "perf" / "member-list"
SCRIPT = PERF_DIR / "member-space-members.k6.js"
STUB = PERF_DIR / "member_list_stub.py"
RESULTS = PERF_DIR / "results"
SUMMARY = RESULTS / "member-list-summary.json"
JSONL = RESULTS / "member-list-metrics.jsonl"
REPORT = RESULTS / "member-list-report.md"

REQUEST_TYPES = [
    "default_list",
    "filter_industry_lifecycle",
    "search_enterprise_name",
    "search_contact_name",
]

P95_LIMIT_MS = 1000.0
ERROR_RATE_LIMIT = 0.005


# ---------------------------------------------------------------------------
# 静态检查：脚本本身
# ---------------------------------------------------------------------------
def test_script_file_exists():
    assert SCRIPT.exists(), "缺少 k6 脚本 %s" % SCRIPT.relative_to(REPO_ROOT)


def test_script_covers_four_request_types():
    text = SCRIPT.read_text(encoding="utf-8")
    for request_type in REQUEST_TYPES:
        assert "'%s'" % request_type in text, "脚本里没有 %s 这一类请求" % request_type
        assert "requestTags('%s'" % request_type in text, "%s 没有打 request_type 标签" % request_type


def test_script_sets_p95_and_error_rate_thresholds():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "p(95)<1000" in text, "缺少 P95 < 1000ms 的阈值"
    assert "rate<0.005" in text, "缺少错误率 < 0.5% 的阈值"
    # 总体 + 四类分组 ⇒ 10 项阈值
    assert "http_req_duration{request_type:" in text
    assert "http_req_failed{request_type:" in text
    assert "thresholds.http_req_duration" in text
    assert "thresholds.http_req_failed" in text


def test_script_reads_address_and_account_from_env():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "__ENV.BASE_URL" in text
    assert "__ENV.TEST_TOKEN" in text
    assert "__ENV.TEST_ACCOUNT" in text
    assert "__ENV.TEST_PASSWORD" in text
    assert "缺少环境变量 BASE_URL" in text, "缺少 BASE_URL 时应当启动失败"


def test_script_covers_pagination_to_page_20():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "MAX_PAGE" in text
    assert "20" in text
    assert "(__ITER % MAX_PAGE) + 1" in text, "默认列表没有轮转翻页"


def test_script_uses_ramping_vus_from_50_to_150():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "ramping-vus" in text
    assert "2m:50,2m:100,2m:150,4m:150" in text, "默认负载阶段应为 50→100→150，共 10 分钟"


# ---------------------------------------------------------------------------
# 结果文件（验收标准 3）
# ---------------------------------------------------------------------------
@pytest.mark.skipif(not SUMMARY.exists(), reason="尚未产出运行结果文件")
def test_results_files_exist():
    for path in (SUMMARY, JSONL, REPORT):
        assert path.exists(), "缺少结果文件 %s" % path.relative_to(REPO_ROOT)


@pytest.mark.skipif(not SUMMARY.exists(), reason="尚未产出运行结果文件")
def test_summary_covers_four_types_with_samples_and_thresholds():
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    groups = {g["request_type"]: g for g in summary["request_types"]}
    assert set(groups) == set(REQUEST_TYPES), "四类请求都要有统计"
    for request_type, group in groups.items():
        assert group["samples"] > 0, "%s 没有有效样本" % request_type
        assert group["p95_ms"] < P95_LIMIT_MS, "%s 的 P95 未小于 1000ms" % request_type
        assert group["error_rate"] < ERROR_RATE_LIMIT, "%s 的错误率未小于 0.5%%" % request_type
    assert summary["overall"]["p95_ms"] < P95_LIMIT_MS
    assert summary["overall"]["error_rate"] < ERROR_RATE_LIMIT
    assert summary["thresholds"], "汇总里必须有阈值判定结果"
    assert all(t["ok"] for t in summary["thresholds"]), "阈值判定应全部通过"


@pytest.mark.skipif(not SUMMARY.exists(), reason="尚未产出运行结果文件")
def test_summary_exit_code_and_pass_consistent():
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    assert summary["exit_code"] == 0, "达标的一轮应当以 0 退出"
    assert summary["pass"] is True
    assert summary["mode"] == "test_env"
    assert summary["started_at_utc"] and summary["finished_at_utc"]


@pytest.mark.skipif(not JSONL.exists(), reason="尚未产出逐请求结果文件")
def test_metrics_jsonl_has_required_fields():
    required = {
        "time",
        "request_type",
        "method",
        "url",
        "status",
        "duration_ms",
        "error",
        "failed",
        "vu",
        "iteration",
        "scenario",
    }
    seen_types = set()
    with JSONL.open(encoding="utf-8") as fh:
        for i, line in enumerate(fh):
            if i >= 200:
                break
            row = json.loads(line)
            assert required.issubset(row.keys()), "逐请求记录缺字段：%s" % (required - set(row))
            assert "<redacted-host>" in row["url"], "URL 没有脱敏"
            seen_types.add(row["request_type"])
    assert seen_types.issubset(set(REQUEST_TYPES))


@pytest.mark.skipif(not REPORT.exists(), reason="尚未产出汇总报告")
def test_report_records_checksums():
    import hashlib

    report = REPORT.read_text(encoding="utf-8")
    for path in (SUMMARY, JSONL):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert digest in report, "报告里没有 %s 的 sha256" % path.name


# ---------------------------------------------------------------------------
# 实跑：达标 ⇒ 退出码 0；不达标 ⇒ 非零退出码（验收标准 1、2）
# ---------------------------------------------------------------------------
def _k6_binary() -> str:
    return shutil.which(os.environ.get("K6_BIN", "k6")) or ""


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="module")
def stub_server():
    """启动本地接口桩（stdlib 实现，无第三方依赖）。"""
    port = _free_port()
    proc = subprocess.Popen(
        [sys.executable, str(STUB), "--port", str(port)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    base_url = "http://127.0.0.1:%d" % port
    deadline = time.time() + 20
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(base_url + "/healthz", timeout=1) as resp:
                if resp.status == 200:
                    break
        except Exception:
            time.sleep(0.2)
    else:  # pragma: no cover
        proc.kill()
        pytest.skip("接口桩没能启动")
    yield base_url
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:  # pragma: no cover
        proc.kill()


@pytest.mark.skipif(not _k6_binary(), reason="本机没有安装 k6")
def test_local_smoke_run_exits_zero_and_covers_four_types(stub_server, tmp_path):
    env = dict(os.environ)
    env.update(
        {
            "BASE_URL": stub_server,
            "TEST_TOKEN": "local",
            "RUN_MODE": "mock",
            "STAGE_PLAN": "8s:3",
            "THINK_TIME_S": "0.2",
            "OUTPUT_DIR": str(tmp_path),
        }
    )
    proc = subprocess.run(
        [_k6_binary(), "run", str(SCRIPT)],
        env=env,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert proc.returncode == 0, "达标的一轮应当以 0 退出：\n%s" % proc.stdout[-4000:]

    summary = json.loads((tmp_path / "member-list-summary.json").read_text(encoding="utf-8"))
    groups = {g["request_type"]: g for g in summary["request_types"]}
    assert set(groups) == set(REQUEST_TYPES)
    for request_type, group in groups.items():
        assert group["samples"] > 0, "%s 没有有效样本" % request_type
        assert group["p95_ms"] < P95_LIMIT_MS
        assert group["error_rate"] < ERROR_RATE_LIMIT


@pytest.mark.skipif(not _k6_binary(), reason="本机没有安装 k6")
def test_threshold_breach_exits_nonzero(stub_server, tmp_path):
    """把 P95 门槛改成 1ms 后，k6 必须以非零码结束。"""
    broken = tmp_path / "broken.js"
    original = SCRIPT.read_text(encoding="utf-8")
    broken.write_text(original.replace("p(95)<1000", "p(95)<1"), encoding="utf-8")

    env = dict(os.environ)
    env.update(
        {
            "BASE_URL": stub_server,
            "TEST_TOKEN": "local",
            "RUN_MODE": "mock",
            "STAGE_PLAN": "8s:3",
            "THINK_TIME_S": "0.2",
            "OUTPUT_DIR": str(tmp_path),
        }
    )
    proc = subprocess.run(
        [_k6_binary(), "run", str(broken)],
        env=env,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert proc.returncode != 0, "阈值不达标时必须以非零码退出"
    assert "thresholds" in (proc.stdout + proc.stderr).lower()
