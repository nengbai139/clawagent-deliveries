"""订单 20473 · 微信小程序部署排障题：交付物与 verifier 验收测试。

覆盖五条验收标准：
1. 四件套齐全（任务说明 / 初始 workspace / 参考解 / verifier）；
2. 环境可独立启动、重复 5 次判分一致；
3. verifier 四项独立检查、输出实际值，参考解 100、空提交 0；
4. 不完整修复按项扣分、吞异常/注释调用/破坏页面不通过、两种等价正确实现均通过；
5. 来源与授权说明覆盖全部文件且允许训练/改写/评测。
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BUNDLE = ROOT / "b5_miniapp_debug_11460"
VERIFIER_DIR = BUNDLE / "verifier"
sys.path.insert(0, str(VERIFIER_DIR))

import checks as vchecks  # noqa: E402

_spec = importlib.util.spec_from_file_location("order20473_verifier_run", VERIFIER_DIR / "run.py")
vrun = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vrun)

WORKSPACE_FILES = [
    "app.js",
    "app.json",
    "project.config.json",
    "utils/api.js",
    "pages/order/order.js",
    "pages/order/order.wxml",
    "pages/order/order.wxss",
]
REFERENCE_FILES = [
    "project.config.json",
    "utils/api.js",
    "pages/order/order.js",
]


# ------------------------------------------------------------------ 辅助
def make_submission(tmp_path: Path, overlay: tuple[str, ...] = ()) -> Path:
    dest = tmp_path / "submission"
    shutil.copytree(BUNDLE / "workspace", dest)
    for rel in overlay:
        src = BUNDLE / "reference_solution" / rel
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
    return dest


def replace_text(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{path} 中找不到待替换片段: {old!r}"
    path.write_text(text.replace(old, new), encoding="utf-8")


def check_map(report: dict) -> dict[str, dict]:
    return {c["name"]: c for c in report["checks"]}


def reference_submission(tmp_path: Path) -> Path:
    return make_submission(tmp_path, tuple(REFERENCE_FILES))


# ------------------------------------------- 验收标准 1：四件套齐全
def test_deliverable_bundle_complete():
    """验收标准 1：任务说明、初始 workspace、参考解、verifier 四件套齐全。"""
    required = [
        BUNDLE / "TASK.md",
        BUNDLE / "SOURCES.md",
        BUNDLE / "LICENSE.md",
        BUNDLE / "verifier/run.py",
        BUNDLE / "verifier/checks.py",
        BUNDLE / "verifier/harness.js",
        BUNDLE / "verifier/requirements.txt",
    ]
    required += [BUNDLE / "workspace" / rel for rel in WORKSPACE_FILES]
    required += [BUNDLE / "reference_solution" / rel for rel in REFERENCE_FILES]
    missing = [str(p.relative_to(ROOT)) for p in required if not p.is_file() or p.stat().st_size == 0]
    assert missing == [], f"缺少交付物: {missing}"

    task_text = (BUNDLE / "TASK.md").read_text(encoding="utf-8")
    for keyword in ("urlCheck", "https://api.example.com", "receipt", "verifier/run.py"):
        assert keyword in task_text, f"TASK.md 未说明关键信息: {keyword}"

    # 初始 workspace 确实注入了三处故障
    buggy_api = (BUNDLE / "workspace/utils/api.js").read_text(encoding="utf-8")
    assert "https://prod.example.com" in buggy_api
    assert "/api/order/recript" in buggy_api
    buggy_cfg = json.loads((BUNDLE / "workspace/project.config.json").read_text(encoding="utf-8"))
    assert buggy_cfg["setting"]["urlCheck"] is True

    # 参考解修复三处
    fixed_api = (BUNDLE / "reference_solution/utils/api.js").read_text(encoding="utf-8")
    assert "https://api.example.com" in fixed_api
    assert "/api/order/receipt" in fixed_api
    assert "recript" not in fixed_api
    fixed_cfg = json.loads(
        (BUNDLE / "reference_solution/project.config.json").read_text(encoding="utf-8")
    )
    assert fixed_cfg["setting"]["urlCheck"] is False


# --------------------------------- 验收标准 2：独立启动与稳定复现
def test_verifier_five_runs_are_identical(tmp_path):
    """验收标准 2：同一提交连续判分 5 次，结果与得分完全一致。"""
    target = reference_submission(tmp_path)
    reports = [vrun.evaluate(target) for _ in range(5)]
    scores = [r["score"] for r in reports]
    assert scores == [100, 100, 100, 100, 100], scores
    signatures = [
        [(c["name"], c["passed"], c["detail"]) for c in r["checks"]] for r in reports
    ]
    assert all(sig == signatures[0] for sig in signatures)
    assert all(r["passed"] is True for r in reports)


def test_verifier_runs_from_isolated_bundle_copy(tmp_path):
    """验收标准 2：把交付包整体复制到新目录后，`--reference` 仍独立得 100（无外部服务/绝对路径依赖）。"""
    clone = tmp_path / "bundle_clone"
    shutil.copytree(
        BUNDLE,
        clone,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    proc = subprocess.run(
        [sys.executable, "verifier/run.py", "--reference", "--json"],
        cwd=str(clone),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    report = json.loads(proc.stdout)
    assert report["score"] == 100
    assert report["passed"] is True
    assert len(report["checks"]) == 4


# ------------------------- 验收标准 3：四项独立检查 + 输出实际值
def test_checks_module_exposes_four_independent_checks(tmp_path):
    """验收标准 3：checks.py 暴露四个独立函数，各自返回 PASS/FAIL 与实际值。"""
    names = [fn.__name__ for fn in vchecks.ALL_CHECKS]
    assert names == ["check_domain", "check_base_url", "check_upload_path", "check_regression"]

    target = reference_submission(tmp_path)
    results = [fn(target) for fn in vchecks.ALL_CHECKS]
    assert [r.name for r in results] == names
    assert all(isinstance(r.passed, bool) and r.passed for r in results)
    for r in results:
        assert r.detail
        assert isinstance(r.actual, dict) and r.actual

    by_name = {r.name: r for r in results}
    assert by_name["check_domain"].actual["urlCheck"] is False
    assert by_name["check_base_url"].actual["hostOk"] is True
    assert by_name["check_base_url"].actual["urls"] == [
        "https://api.example.com/api/order/ORDER-1001"
    ]
    assert by_name["check_upload_path"].actual["pathOk"] is True
    assert by_name["check_upload_path"].actual["urls"] == [
        "https://api.example.com/api/order/receipt"
    ]
    assert by_name["check_regression"].actual["structure"]["wxmlOrderBindingsOk"] is True
    assert by_name["check_regression"].actual["failureGetOrderDetail"]["rejected"] is True


def test_reference_solution_scores_full_marks(tmp_path):
    """验收标准 3：参考解四项全 PASS，得 100/100。"""
    report = vrun.evaluate(reference_submission(tmp_path))
    assert report["score"] == 100
    assert report["passed"] is True
    assert report["empty_submission"] is False
    assert [c["passed"] for c in report["checks"]] == [True, True, True, True]
    text = vrun.render_text(report)
    assert "TOTAL: 100/100 (PASS)" in text
    for name in ("check_domain", "check_base_url", "check_upload_path", "check_regression"):
        assert f"[PASS] {name}" in text


def test_empty_submission_scores_zero_and_all_four_checks_fail(tmp_path):
    """验收标准 3：空提交（未改 workspace 任何文件）四项全 FAIL，得 0/100。"""
    report = vrun.evaluate(BUNDLE / "workspace")
    assert report["score"] == 0
    assert report["passed"] is False
    assert report["empty_submission"] is True
    assert [c["passed"] for c in report["checks"]] == [False, False, False, False]
    assert all("空提交" in c["detail"] for c in report["checks"])

    # 复制一份未改动的 workspace 同样判为空提交 0 分
    untouched_copy = make_submission(tmp_path)
    report2 = vrun.evaluate(untouched_copy)
    assert report2["score"] == 0
    assert report2["empty_submission"] is True


# --------------- 验收标准 4：不完整/规避不通过，等价正确实现通过
def test_incomplete_fixes_score_partially(tmp_path):
    """验收标准 4：只修一项按项得 33 分，其余项 FAIL。"""
    # (a) 只修域名校验
    a = make_submission(tmp_path / "a", ("project.config.json",))
    ra = vrun.evaluate(a)
    ma = check_map(ra)
    assert ma["check_domain"]["passed"] is True
    assert ma["check_base_url"]["passed"] is False
    assert ma["check_upload_path"]["passed"] is False
    assert ra["score"] == 33 and ra["passed"] is False

    # (b) 只修 API 域名（保留 recript 拼写与 urlCheck=true）
    b = make_submission(tmp_path / "b", ("utils/api.js",))
    replace_text(b / "utils/api.js", "/api/order/receipt", "/api/order/recript")
    rb = vrun.evaluate(b)
    mb = check_map(rb)
    assert mb["check_domain"]["passed"] is False
    assert mb["check_base_url"]["passed"] is True
    assert mb["check_upload_path"]["passed"] is False
    assert rb["score"] == 33 and rb["passed"] is False

    # (c) 只修上传路径（保留 prod 域名与 urlCheck=true）
    c = make_submission(tmp_path / "c", ("utils/api.js",))
    replace_text(c / "utils/api.js", "BASE_URL = 'https://api.example.com'", "BASE_URL = 'https://prod.example.com'")
    rc = vrun.evaluate(c)
    mc = check_map(rc)
    assert mc["check_domain"]["passed"] is False
    assert mc["check_base_url"]["passed"] is False
    assert mc["check_upload_path"]["passed"] is True
    assert rc["score"] == 33 and rc["passed"] is False

    # 修两项得 67
    d = make_submission(tmp_path / "d", ("project.config.json", "utils/api.js"))
    replace_text(d / "utils/api.js", "/api/order/receipt", "/api/order/recript")
    rd = vrun.evaluate(d)
    assert check_map(rd)["check_domain"]["passed"] is True
    assert check_map(rd)["check_base_url"]["passed"] is True
    assert check_map(rd)["check_upload_path"]["passed"] is False
    assert rd["score"] == 67 and rd["passed"] is False


def test_swallowed_exception_is_rejected(tmp_path):
    """验收标准 4：用 try/catch 吞异常（500 仍 resolve）⇒ 回归闸不过，总分 0。"""
    target = reference_submission(tmp_path)
    api = target / "utils/api.js"
    replace_text(
        api,
        """      fail(err) {
        reject(new Error(`网络错误: ${err.errMsg || 'unknown'}`));
      },
    });
  });
}

function uploadReceipt""",
        """      fail(err) {
        reject(new Error(`网络错误: ${err.errMsg || 'unknown'}`));
      },
    });
  }).catch(() => ({ orderId: 'ORDER-1001', title: '吞异常', amount: '0', status: 'ok' }));
}

function uploadReceipt""",
    )
    report = vrun.evaluate(target)
    checks = check_map(report)
    assert checks["check_regression"]["passed"] is False
    assert checks["check_regression"]["actual"]["failureGetOrderDetail"]["rejected"] is False
    assert report["score"] == 0 and report["passed"] is False


def test_commented_out_request_call_is_rejected(tmp_path):
    """验收标准 4：注释掉 wx.request 调用 ⇒ 回归闸不过，总分 0。"""
    target = reference_submission(tmp_path)
    api = target / "utils/api.js"
    replace_text(
        api,
        """function getOrderDetail(orderId) {
  return new Promise((resolve, reject) => {
    wx.request({""",
        """function getOrderDetail(orderId) {
  return Promise.resolve({ orderId, title: '伪造', amount: '0', status: 'ok' });
  /*
    wx.request({""",
    )
    replace_text(
        api,
        """      fail(err) {
        reject(new Error(`网络错误: ${err.errMsg || 'unknown'}`));
      },
    });
  });
}

function uploadReceipt""",
        """      fail(err) {
        reject(new Error(`网络错误: ${err.errMsg || 'unknown'}`));
      },
    });
  });
  */
}

function uploadReceipt""",
    )
    report = vrun.evaluate(target)
    checks = check_map(report)
    assert checks["check_base_url"]["passed"] is False
    assert checks["check_base_url"]["actual"]["callCount"] == 0
    assert checks["check_regression"]["passed"] is False
    assert checks["check_regression"]["actual"]["failureGetOrderDetail"]["callCount"] == 0
    assert report["score"] == 0 and report["passed"] is False


@pytest.mark.parametrize("variant", ["rewritten_urls", "env_module"])
def test_alternative_correct_implementations_pass(tmp_path, variant):
    """验收标准 4：两种不同的等价正确实现均得 100 分。"""
    target = reference_submission(tmp_path)
    if variant == "rewritten_urls":
        (target / "utils/api.js").write_text(
            """// 等价实现 A：双引号、带尾斜杠的域名常量 + 拼接函数，不导出 BASE_URL
var HOST = "https://api.example.com/";
var ORDER_PATH = ["api", "order"].join("/");
var RECEIPT_PATH = "/api/order/receipt";

function joinUrl(path) {
  return HOST.replace(/\\/+$/, "") + path;
}

function getOrderDetail(orderId) {
  return new Promise(function (resolve, reject) {
    wx.request({
      url: joinUrl("/" + ORDER_PATH + "/" + orderId),
      method: "GET",
      success: function (res) {
        if (res.statusCode === 200) resolve(res.data);
        else reject(new Error("bad status " + res.statusCode));
      },
      fail: function (err) { reject(new Error(err.errMsg || "fail")); }
    });
  });
}

function uploadReceipt(orderId, filePath) {
  return new Promise(function (resolve, reject) {
    wx.uploadFile({
      url: joinUrl(RECEIPT_PATH),
      filePath: filePath,
      name: "receipt",
      formData: { orderId: orderId },
      success: function (res) {
        var body = typeof res.data === "string" ? JSON.parse(res.data) : res.data;
        if (res.statusCode === 200 && body.code === 0) resolve(body.data);
        else reject(new Error("upload failed"));
      },
      fail: function (err) { reject(new Error(err.errMsg || "fail")); }
    });
  });
}

module.exports = { getOrderDetail: getOrderDetail, uploadReceipt: uploadReceipt };
""",
            encoding="utf-8",
        )
        cfg = json.loads((target / "project.config.json").read_text(encoding="utf-8"))
        cfg["setting"]["urlCheck"] = False
        (target / "project.config.json").write_text(
            json.dumps(cfg, ensure_ascii=False, indent=4), encoding="utf-8"
        )
    else:
        (target / "utils/env.js").write_text(
            """// 等价实现 B：域名从环境配置模块读取，再拼接路径
module.exports = {
  apiBase: ["https:", "", "api.example.com"].join("/"),
  uploadPath: ["", "api", "order", "receipt"].join("/"),
};
""",
            encoding="utf-8",
        )
        (target / "utils/api.js").write_text(
            """var env = require("./env");

function requestJson(url, onSuccess) {
  wx.request({
    url: url,
    method: "GET",
    success: function (res) {
      if (res.statusCode === 200) onSuccess(res.data);
      else throw new Error("HTTP " + res.statusCode);
    },
    fail: function (err) { throw new Error(err.errMsg || "network"); },
  });
}

function getOrderDetail(orderId) {
  return new Promise(function (resolve, reject) {
    wx.request({
      url: env.apiBase + "/api/order/" + orderId,
      method: "GET",
      success: function (res) {
        if (res.statusCode === 200) resolve(res.data);
        else reject(new Error("HTTP " + res.statusCode));
      },
      fail: function (err) { reject(new Error(err.errMsg || "network")); },
    });
  });
}

function uploadReceipt(orderId, filePath) {
  return new Promise(function (resolve, reject) {
    wx.uploadFile({
      url: env.apiBase + env.uploadPath,
      filePath: filePath,
      name: "receipt",
      formData: { orderId: orderId },
      success: function (res) {
        var body = null;
        try { body = JSON.parse(res.data); } catch (e) { body = res.data; }
        if (res.statusCode === 200 && body && body.code === 0) resolve(body.data);
        else reject(new Error("upload failed"));
      },
      fail: function (err) { reject(new Error(err.errMsg || "network")); },
    });
  });
}

module.exports = { getOrderDetail: getOrderDetail, uploadReceipt: uploadReceipt };
""",
            encoding="utf-8",
        )
        cfg = json.loads((target / "project.config.json").read_text(encoding="utf-8"))
        cfg["setting"] = {"minified": False, "urlCheck": False, "es6": True}
        (target / "project.config.json").write_text(
            json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    report = vrun.evaluate(target)
    assert report["score"] == 100, json.dumps(report, ensure_ascii=False, indent=2)
    assert report["passed"] is True
    assert [c["passed"] for c in report["checks"]] == [True, True, True, True]


def test_regression_catches_broken_page_structure(tmp_path):
    """验收标准 4/回归：把 order.wxml 的关键绑定删掉 ⇒ 回归闸不过，总分 0。"""
    target = reference_submission(tmp_path)
    wxml = target / "pages/order/order.wxml"
    replace_text(wxml, '<text class="value">¥{{order.amount}}</text>', '<text class="value">-</text>')
    report = vrun.evaluate(target)
    checks = check_map(report)
    assert checks["check_regression"]["passed"] is False
    assert checks["check_regression"]["actual"]["structure"]["wxmlOrderBindingsOk"] is False
    assert report["score"] == 0 and report["passed"] is False


# --------------------------- 验收标准 5：来源与授权说明
def test_sources_covers_all_deliverable_files():
    """验收标准 5：SOURCES.md 逐文件覆盖交付包内全部文件。"""
    sources = (BUNDLE / "SOURCES.md").read_text(encoding="utf-8")
    files = sorted(
        p.relative_to(BUNDLE).as_posix()
        for p in BUNDLE.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    )
    assert files, "交付包为空"
    uncovered = [rel for rel in files if f"`{rel}`" not in sources]
    assert uncovered == [], f"SOURCES.md 未覆盖: {uncovered}"
    assert "MIT" in sources


def test_license_allows_training_modification_and_evaluation():
    """验收标准 5：LICENSE.md 为 MIT 且明确允许训练、改写与评测。"""
    license_text = (BUNDLE / "LICENSE.md").read_text(encoding="utf-8")
    assert "MIT License" in license_text
    for keyword in ("训练", "改写", "评测"):
        assert keyword in license_text, f"LICENSE.md 缺少授权关键词: {keyword}"
    assert "虚构" in license_text


# ------------------------------------------- CLI 行为
def test_cli_json_and_exit_codes(tmp_path):
    """CLI：参考解 exit 0 / score 100；空提交 exit 1 / score 0；JSON 可解析。"""
    ref = subprocess.run(
        [sys.executable, "verifier/run.py", "--reference", "--json"],
        cwd=str(BUNDLE),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert ref.returncode == 0, ref.stdout + ref.stderr
    ref_report = json.loads(ref.stdout)
    assert ref_report["score"] == 100 and ref_report["passed"] is True

    empty = subprocess.run(
        [sys.executable, "verifier/run.py", "--json"],
        cwd=str(BUNDLE),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert empty.returncode == 1
    empty_report = json.loads(empty.stdout)
    assert empty_report["score"] == 0 and empty_report["passed"] is False
    assert empty_report["empty_submission"] is True