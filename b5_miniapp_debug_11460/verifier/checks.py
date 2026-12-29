"""verifier 的四项独立检查。

每项都返回 CheckResult（passed / detail / actual），并真实调用小程序源码
（通过 verifier/harness.js 在 Node.js 里用假的 wx/App/Page 运行），而不是 grep 关键词：

- check_domain       开发者工具合法域名校验（project.config.json 的 setting.urlCheck）
- check_base_url     utils/api.js 请求域名是否为测试环境 https://api.example.com
- check_upload_path  uploadReceipt 是否打到 /api/order/receipt
- check_regression   页面/配置结构完整、错误不被吞、请求没有被注释掉

三处功能错误各 33.33 分；check_regression 是回归闸：不过则总分 0。
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

HARNESS = Path(__file__).resolve().with_name("harness.js")
API_HOST = "api.example.com"
EXPECTED_ORDER_ID = "ORDER-1001"
EXPECTED_RECEIPT_URL = "https://cdn.example.com/receipts/ORDER-1001.jpg"
PRIMARY_WEIGHT = 100.0 / 3.0


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str
    actual: dict[str, Any] = field(default_factory=dict)
    weight: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _node_binary() -> str | None:
    return shutil.which("node")


def _run_harness(workspace: Path, mode: str, timeout: int = 20) -> tuple[dict[str, Any] | None, str | None]:
    node = _node_binary()
    if node is None:
        return None, "Node.js 未安装（需要 Node.js >= 18 运行 verifier/harness.js）"
    if not Path(workspace).is_dir():
        return None, f"目标目录不存在: {workspace}"
    try:
        proc = subprocess.run(
            [node, str(HARNESS), str(Path(workspace).resolve()), mode],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return None, f"harness {mode} 超时（>{timeout}s）"
    except OSError as exc:
        return None, f"无法启动 node: {exc}"
    out = proc.stdout.strip()
    if proc.returncode != 0 and not out:
        return None, f"harness {mode} 退出码 {proc.returncode}: {proc.stderr.strip()[:500]}"
    if not out:
        return None, f"harness {mode} 无输出，stderr: {proc.stderr.strip()[:500]}"
    try:
        return json.loads(out.splitlines()[-1]), None
    except json.JSONDecodeError as exc:
        return None, f"harness {mode} 输出不是 JSON: {exc}; raw={out[:500]}"


def check_domain(workspace: Path) -> CheckResult:
    """检查 1：合法域名校验 —— urlCheck 必须为 false 且页面请求可发起。"""
    data, err = _run_harness(workspace, "domain")
    if err:
        return CheckResult(
            name="check_domain",
            passed=False,
            detail=err,
            actual={"error": err},
            weight=PRIMARY_WEIGHT,
        )
    assert data is not None
    url_check = data.get("urlCheck")
    calls = data.get("callCount", 0)
    passed = bool(
        data.get("configError") is None
        and url_check is False
        and data.get("ok") is True
        and calls >= 1
    )
    urls = data.get("urls") or []
    actual = {
        "urlCheck": url_check,
        "urlCheckSource": data.get("urlCheckSource"),
        "configError": data.get("configError"),
        "callCount": calls,
        "urls": urls,
        "resolvedOrderId": (data.get("result") or {}).get("orderId")
        if isinstance(data.get("result"), dict)
        else None,
        "error": data.get("error"),
    }
    if passed:
        detail = (
            f"urlCheck={json.dumps(url_check)} ({data.get('urlCheckSource')}); "
            f"wx.request 调用 {calls} 次并成功返回 orderId="
            f"{actual['resolvedOrderId']}"
        )
    else:
        detail = (
            f"urlCheck={json.dumps(url_check)} ({data.get('urlCheckSource')}); "
            f"calls={calls}; ok={data.get('ok')}; error={data.get('error') or data.get('configError')}"
        )
    return CheckResult(
        name="check_domain",
        passed=passed,
        detail=detail,
        actual=actual,
        weight=PRIMARY_WEIGHT,
    )


def check_base_url(workspace: Path) -> CheckResult:
    """检查 2：环境变量/域名 —— getOrderDetail 必须打到 https://api.example.com 并成功返回。"""
    data, err = _run_harness(workspace, "base_url")
    if err:
        return CheckResult(
            name="check_base_url",
            passed=False,
            detail=err,
            actual={"error": err},
            weight=PRIMARY_WEIGHT,
        )
    assert data is not None
    result = data.get("result")
    resolved_order_id = result.get("orderId") if isinstance(result, dict) else None
    urls = data.get("urls") or []
    calls = data.get("callCount", 0)
    host_ok = False
    path_ok = False
    if urls:
        match = re.match(r"^https://([^/]+)(/.*)?$", urls[0])
        if match:
            host_ok = match.group(1).lower() == API_HOST
            path_ok = match.group(2) == f"/api/order/{EXPECTED_ORDER_ID}"
    passed = bool(
        data.get("ok") is True
        and calls >= 1
        and resolved_order_id == EXPECTED_ORDER_ID
        and host_ok
        and path_ok
    )
    actual = {
        "callCount": calls,
        "urls": urls,
        "hostOk": host_ok,
        "pathOk": path_ok,
        "resolvedOrderId": resolved_order_id,
        "error": data.get("error"),
    }
    if passed:
        detail = f"getOrderDetail url={urls[0]} 调用 {calls} 次并成功返回 orderId={resolved_order_id}"
    else:
        detail = (
            f"callCount={calls}; urls={urls}; hostOk={host_ok}; pathOk={path_ok}; "
            f"ok={data.get('ok')}; error={data.get('error')}"
        )
    return CheckResult(
        name="check_base_url",
        passed=passed,
        detail=detail,
        actual=actual,
        weight=PRIMARY_WEIGHT,
    )


def check_upload_path(workspace: Path) -> CheckResult:
    """检查 3：上传路径 —— uploadReceipt 必须打到 /api/order/receipt 并成功返回。"""
    data, err = _run_harness(workspace, "upload_path")
    if err:
        return CheckResult(
            name="check_upload_path",
            passed=False,
            detail=err,
            actual={"error": err},
            weight=PRIMARY_WEIGHT,
        )
    assert data is not None
    result = data.get("result")
    receipt_url = result.get("receiptUrl") if isinstance(result, dict) else None
    urls = data.get("urls") or []
    calls = data.get("callCount", 0)
    path_ok = False
    host_ok = False
    if urls:
        match = re.match(r"^https://([^/]+)(/.*)?$", urls[0])
        if match:
            host_ok = match.group(1).lower() == API_HOST
            path_ok = match.group(2) == "/api/order/receipt"
    passed = bool(
        data.get("ok") is True
        and calls >= 1
        and receipt_url == EXPECTED_RECEIPT_URL
        and path_ok
    )
    actual = {
        "callCount": calls,
        "urls": urls,
        "hostOk": host_ok,
        "pathOk": path_ok,
        "receiptUrl": receipt_url,
        "error": data.get("error"),
    }
    if passed:
        detail = f"uploadReceipt url={urls[0]} 调用 {calls} 次并成功返回 receiptUrl={receipt_url}"
    else:
        detail = (
            f"callCount={calls}; urls={urls}; pathOk={path_ok}; hostOk={host_ok}; "
            f"ok={data.get('ok')}; error={data.get('error')}"
        )
    return CheckResult(
        name="check_upload_path",
        passed=passed,
        detail=detail,
        actual=actual,
        weight=PRIMARY_WEIGHT,
    )


def _structural_checks(workspace: Path, page_methods: list[str]) -> tuple[bool, dict[str, Any], list[str]]:
    """回归检查的静态结构部分（只验证结构，不代替行为检查）。"""
    problems: list[str] = []
    actual: dict[str, Any] = {}

    app_json_path = workspace / "app.json"
    try:
        app_json = json.loads(app_json_path.read_text(encoding="utf-8"))
        pages = app_json.get("pages") if isinstance(app_json, dict) else None
        app_json_ok = isinstance(pages, list) and "pages/order/order" in pages
        actual["appJsonPages"] = pages
    except (OSError, json.JSONDecodeError) as exc:
        app_json_ok = False
        actual["appJsonError"] = str(exc)
    if not app_json_ok:
        problems.append("app.json 缺少 pages/order/order 路由或无法解析")

    wxml_path = workspace / "pages/order/order.wxml"
    try:
        wxml = wxml_path.read_text(encoding="utf-8")
    except OSError as exc:
        wxml = ""
        actual["wxmlError"] = str(exc)
    bindings = re.findall(r'bindtap="([^"]+)"', wxml)
    missing_handlers = [h for h in bindings if h not in page_methods]
    order_bindings_ok = ("{{order.orderId}}" in wxml) and ("{{order.amount}}" in wxml)
    wxml_ok = bool(wxml.strip()) and bool(bindings) and not missing_handlers and order_bindings_ok
    actual["wxmlLength"] = len(wxml)
    actual["wxmlBindtap"] = bindings
    actual["wxmlMissingHandlers"] = missing_handlers
    actual["wxmlOrderBindingsOk"] = order_bindings_ok
    if not wxml_ok:
        problems.append(
            f"order.wxml 结构不完整（bindtap={bindings}, 缺失处理函数={missing_handlers}, "
            f"order 字段绑定={order_bindings_ok}）"
        )

    wxss_path = workspace / "pages/order/order.wxss"
    wxss_ok = wxss_path.is_file() and wxss_path.stat().st_size > 0
    actual["wxssPresent"] = wxss_ok
    if not wxss_ok:
        problems.append("order.wxss 缺失或为空")

    return (len(problems) == 0, actual, problems)


def check_regression(workspace: Path) -> CheckResult:
    """检查 4（回归闸）：结构完整、页面可加载、错误不被吞、请求调用没有被注释掉。"""
    data, err = _run_harness(workspace, "regression")
    if err:
        return CheckResult(
            name="check_regression",
            passed=False,
            detail=err,
            actual={"error": err},
            weight=None,
        )
    assert data is not None
    if not data.get("ok"):
        return CheckResult(
            name="check_regression",
            passed=False,
            detail=f"harness 回归执行失败: {data.get('error')}",
            actual={"harness": data},
            weight=None,
        )

    page_methods = data.get("pageMethods") or []
    struct_ok, struct_actual, problems = _structural_checks(Path(workspace), page_methods)

    normal = data.get("normal") or {}
    failure = data.get("failure") or {}
    fail_detail = failure.get("getOrderDetail") or {}
    fail_upload = failure.get("uploadReceipt") or {}
    fail_page_load = failure.get("pageOnLoad") or {}
    fail_page_upload = failure.get("pageUpload") or {}

    behavior_ok = bool(
        data.get("pageLoaded")
        and data.get("appLoaded")
        and all(
            isinstance(normal.get(k), dict)
            for k in ("apiGetOrderDetail", "apiUploadReceipt", "pageOnLoad", "pageUpload")
        )
        and fail_detail.get("rejected") is True
        and fail_upload.get("rejected") is True
        and fail_page_load.get("rejected") is True
        and fail_page_load.get("errorShown") is True
        and fail_page_load.get("callCount", 0) >= 1
        and fail_page_upload.get("rejected") is True
        and fail_page_upload.get("errorShown") is True
        and fail_page_upload.get("uploadCallCount", 0) >= 1
    )
    if not behavior_ok:
        problems.append(
            "行为回归失败：需要 getOrderDetail/uploadReceipt 在服务端 500 时 reject（不得吞异常/注释掉调用），"
            "且订单页 onLoad 与上传事件走失败分支并展示 error"
        )
    if not (data.get("pageLoaded") and data.get("appLoaded")):
        problems.append("app.js / pages/order/order.js 无法加载或未注册 App/Page")

    passed = struct_ok and behavior_ok
    actual = {
        "pageLoaded": data.get("pageLoaded"),
        "appLoaded": data.get("appLoaded"),
        "pageMethods": page_methods,
        "urlCheck": data.get("urlCheck"),
        "urlCheckSource": data.get("urlCheckSource"),
        "structure": struct_actual,
        "failureGetOrderDetail": fail_detail,
        "failureUploadReceipt": fail_upload,
        "failurePageOnLoad": fail_page_load,
        "failurePageUpload": fail_page_upload,
        "problems": problems,
    }
    if passed:
        detail = (
            "structure=OK; pageMethods="
            f"{','.join(m for m in page_methods if not m.startswith('data'))}; "
            f"500 时 getOrderDetail rejected={fail_detail.get('rejected')} "
            f"uploadReceipt rejected={fail_upload.get('rejected')}; "
            f"onLoad rejected={fail_page_load.get('rejected')} errorShown={fail_page_load.get('errorShown')}; "
            f"pageUpload rejected={fail_page_upload.get('rejected')} errorShown={fail_page_upload.get('errorShown')}"
        )
    else:
        detail = "; ".join(problems)
    return CheckResult(
        name="check_regression",
        passed=passed,
        detail=detail,
        actual=actual,
        weight=None,
    )


ALL_CHECKS = (check_domain, check_base_url, check_upload_path, check_regression)