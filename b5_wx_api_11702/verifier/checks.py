"""Verifier 的 7 条独立检查（4 功能 + 2 回归用例 + 1 变异杀死率）。

- 检查 1：环境独立启动两次 + 健康检查 + 性能口径（3 轮 × 30 请求）；
- 检查 2：Bearer 令牌鉴权（功能 1）；
- 检查 3：会员等级查询分页与边界（功能 2）；
- 检查 4：POST /sync 幂等与冲突（功能 3）；
- 检查 5：小程序页面跳转 → 请求头 → 后端接口联调（功能 4，交互）；
- 检查 6：回归（输入校验/未知 openid + upsert 不产生重复行，共 2 个回归用例）；
- 检查 7：变异杀死率（对参考解注入 5 个缺陷，全部必须被对应检查发现）。
"""

from __future__ import annotations

import json
import math
import re
import shutil
import sqlite3
import statistics
import tempfile
import time
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from verifier import mock_client
from verifier.mock_client import (
    MockClient,
    ServerProcess,
    auth_headers,
    error_code,
    extract_path_and_query,
    get_token,
    materialize_candidate,
)

SERVICE_HEALTH = {"status": "ok", "service": "b5-member-api"}
SEED_TOTAL = 7
PERF_ROUNDS = 3
PERF_SAMPLES_PER_ROUND = 30
PERF_MEDIAN_THRESHOLD_MS = 1000.0
PERF_P95_THRESHOLD_MS = 2000.0
PERF_ERROR_RATE_THRESHOLD = 0.001


class CheckFailed(AssertionError):
    """检查未通过。"""


@dataclass
class CheckOutcome:
    name: str
    passed: bool
    detail: str
    metrics: dict[str, Any] = field(default_factory=dict)


@dataclass
class Context:
    candidate_root: Path
    root: Path
    db_path: Path
    client: MockClient
    _token: str | None = None

    def token(self) -> str:
        if self._token is None:
            self._token = get_token(self.client)
        return self._token

    def headers(self) -> dict[str, str]:
        return auth_headers(self.token())


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise CheckFailed(message)


def _json_dict(response: mock_client.HttpResponse, context: str) -> dict:
    _assert(
        isinstance(response.json, dict),
        f"{context}: 响应不是 JSON 对象 (status={response.status}, body={response.body_text[:200]})",
    )
    return response.json


def _expect_status(
    response: mock_client.HttpResponse, expected_status: int, context: str
) -> dict:
    _assert(
        response.status == expected_status,
        f"{context}: 期望 HTTP {expected_status}，实际 {response.status}，body={response.body_text[:200]}",
    )
    return _json_dict(response, context)


def _expect_error(
    response: mock_client.HttpResponse,
    expected_status: int,
    expected_code: str,
    context: str,
) -> None:
    body = _expect_status(response, expected_status, context)
    code = error_code(response)
    _assert(
        code == expected_code,
        f"{context}: 期望错误码 {expected_code}，实际 {code}，body={body}",
    )


def _sqlite_scalar(db_path: Path, sql: str, params: tuple[Any, ...] = ()) -> Any:
    conn = sqlite3.connect(str(db_path))
    try:
        row = conn.execute(sql, params).fetchone()
        return row[0] if row else None
    finally:
        conn.close()


def _percentile(values: list[float], percentile: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = math.ceil(percentile / 100.0 * len(ordered)) - 1
    index = max(0, min(index, len(ordered) - 1))
    return ordered[index]


def _outcome(name: str, detail: str, metrics: dict[str, Any] | None = None) -> CheckOutcome:
    return CheckOutcome(name=name, passed=True, detail=detail, metrics=metrics or {})


# ---------------------------------------------------------------------------
# 检查 1：环境独立启动两次 + 健康检查 + 性能
# ---------------------------------------------------------------------------
def run_check_1_environment_boot(
    candidate_root: Path, work_dir: Path | None = None
) -> CheckOutcome:
    with tempfile.TemporaryDirectory(
        prefix="b5-check1-", dir=str(work_dir) if work_dir else None
    ) as tmp:
        tmp_path = Path(tmp)
        root = materialize_candidate(candidate_root, tmp_path / "solution")
        db_path = tmp_path / "members.db"

        boot_results = []
        for index in (1, 2):
            with ServerProcess(root, db_path) as server:
                client = MockClient(server.base_url)
                health = client.get("/health")
                body = _expect_status(health, 200, f"第 {index} 次启动 /health")
                _assert(
                    body == SERVICE_HEALTH,
                    f"第 {index} 次启动 /health 固定 JSON 不一致: {body}",
                )
                boot_results.append({"boot": index, "status": 200})

        members_table = _sqlite_scalar(
            db_path,
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='members'",
        )
        member_count = _sqlite_scalar(db_path, "SELECT COUNT(*) FROM members")
        migration_count = _sqlite_scalar(db_path, "SELECT COUNT(*) FROM schema_migrations")
        _assert(members_table == 1, "启动两次后 members 表不存在")
        _assert(
            member_count == SEED_TOTAL,
            f"种子数据条数应为 {SEED_TOTAL}，实际 {member_count}",
        )
        _assert(
            isinstance(migration_count, int) and migration_count >= 1,
            "schema_migrations 未记录迁移版本",
        )

        # 性能/稳定性口径：3 轮 × 30 请求，每轮取中位耗时，P95 取全样本升序
        round_medians: list[float] = []
        all_latencies: list[float] = []
        errors = 0
        total_requests = 0
        with ServerProcess(root, db_path) as server:
            client = MockClient(server.base_url)
            token = get_token(client)
            headers = auth_headers(token)
            for _round in range(PERF_ROUNDS):
                latencies: list[float] = []
                for _sample in range(PERF_SAMPLES_PER_ROUND):
                    started = time.perf_counter()
                    try:
                        response = client.get("/level?page=1&size=5", headers=headers)
                    except Exception:  # noqa: BLE001 - 记为异常响应
                        errors += 1
                        total_requests += 1
                        continue
                    elapsed_ms = (time.perf_counter() - started) * 1000.0
                    total_requests += 1
                    if response.status != 200:
                        errors += 1
                    latencies.append(elapsed_ms)
                    all_latencies.append(elapsed_ms)
                round_medians.append(
                    statistics.median(latencies) if latencies else float("inf")
                )

        median_ms = statistics.median(round_medians)
        p95_ms = _percentile(all_latencies, 95)
        error_rate = errors / total_requests if total_requests else 1.0
        _assert(
            error_rate <= PERF_ERROR_RATE_THRESHOLD,
            f"错误率 {error_rate:.4f} 超过阈值 {PERF_ERROR_RATE_THRESHOLD}",
        )
        _assert(
            median_ms <= PERF_MEDIAN_THRESHOLD_MS,
            f"中位耗时 {median_ms:.2f}ms 超过阈值 {PERF_MEDIAN_THRESHOLD_MS}ms",
        )
        _assert(
            p95_ms <= PERF_P95_THRESHOLD_MS,
            f"P95 {p95_ms:.2f}ms 超过阈值 {PERF_P95_THRESHOLD_MS}ms",
        )

        metrics = {
            "boot_count": 2,
            "health": SERVICE_HEALTH,
            "seed_members": member_count,
            "migrations_applied": migration_count,
            "perf_rounds": PERF_ROUNDS,
            "perf_samples_per_round": PERF_SAMPLES_PER_ROUND,
            "perf_total_requests": total_requests,
            "perf_round_medians_ms": [round(m, 3) for m in round_medians],
            "perf_median_ms": round(median_ms, 3),
            "perf_p95_ms": round(p95_ms, 3),
            "perf_error_rate": round(error_rate, 6),
            "perf_median_threshold_ms": PERF_MEDIAN_THRESHOLD_MS,
            "perf_p95_threshold_ms": PERF_P95_THRESHOLD_MS,
            "perf_error_rate_threshold": PERF_ERROR_RATE_THRESHOLD,
        }
        return _outcome(
            "check_1_environment_boot",
            f"启动 2 次均 200；种子 {member_count} 条；请求 {total_requests} 次，"
            f"中位 {median_ms:.2f}ms、P95 {p95_ms:.2f}ms、错误率 {error_rate:.4f}",
            metrics,
        )


# ---------------------------------------------------------------------------
# 检查 2：Bearer 令牌鉴权（功能 1）
# ---------------------------------------------------------------------------
def run_check_2_bearer_auth(ctx: Context) -> CheckOutcome:
    unauth = ctx.client.get("/level?openid=openid-demo-001&page=1&size=10")
    _expect_error(unauth, 401, "unauthenticated", "GET /level 无 Authorization")

    bad_token = ctx.client.get(
        "/level?openid=openid-demo-001&page=1&size=10",
        headers={"Authorization": "Bearer not-a-valid-token"},
    )
    _expect_error(bad_token, 401, "invalid_token", "GET /level 非法令牌")

    wrong_scheme = ctx.client.get(
        "/level?openid=openid-demo-001&page=1&size=10",
        headers={"Authorization": "Token abc.def"},
    )
    _expect_error(wrong_scheme, 401, "unauthenticated", "GET /level 非 Bearer 方案")

    sync_unauth = ctx.client.post_json(
        "/sync",
        {"openid": "openid-sync-auth", "level": "gold", "points": 10},
        headers={"Idempotency-Key": "auth-check-key-1"},
    )
    _expect_error(sync_unauth, 401, "unauthenticated", "POST /sync 无 Authorization")

    ok = ctx.client.get(
        "/level?openid=openid-demo-001&page=1&size=10", headers=ctx.headers()
    )
    body = _expect_status(ok, 200, "GET /level 合法令牌")
    items = body.get("items")
    _assert(
        isinstance(items, list) and len(items) == 1 and items[0].get("openid") == "openid-demo-001",
        f"合法令牌查询结果不正确: {body}",
    )
    return _outcome(
        "check_2_bearer_auth",
        "无令牌/非法令牌/非 Bearer 均 401，合法令牌 200",
        {"cases": 5, "unauthorized_status": 401},
    )


# ---------------------------------------------------------------------------
# 检查 3：分页与边界（功能 2）
# ---------------------------------------------------------------------------
def run_check_3_pagination(ctx: Context) -> CheckOutcome:
    headers = ctx.headers()
    expected_p1 = ["openid-demo-005", "openid-demo-004", "openid-demo-002"]
    expected_p2 = ["openid-demo-007", "openid-demo-006", "openid-demo-003"]
    expected_p3 = ["openid-demo-001"]

    def fetch(path: str) -> dict:
        response = ctx.client.get(path, headers=headers)
        return _expect_status(response, 200, f"GET {path}")

    page1 = fetch("/level?page=1&size=3")
    _assert(
        [item.get("openid") for item in page1.get("items", [])] == expected_p1,
        f"第 1 页排序错误: {[i.get('openid') for i in page1.get('items', [])]}",
    )
    _assert(
        page1.get("total") == SEED_TOTAL
        and page1.get("total_pages") == 3
        and page1.get("page") == 1
        and page1.get("size") == 3
        and page1.get("has_next") is True,
        f"第 1 页分页元数据错误: {page1}",
    )
    for item in page1["items"]:
        _assert(
            set(item.keys()) == {"id", "openid", "level", "points", "updated_at"},
            f"item 字段集合不正确: {item}",
        )
        _assert(isinstance(item["points"], int), f"points 不是整数: {item}")

    page2 = fetch("/level?page=2&size=3")
    _assert(
        [item.get("openid") for item in page2.get("items", [])] == expected_p2,
        f"第 2 页排序错误: {[i.get('openid') for i in page2.get('items', [])]}",
    )
    _assert(page2.get("has_next") is True, "第 2 页 has_next 应为 true")

    page3 = fetch("/level?page=3&size=3")
    _assert(
        [item.get("openid") for item in page3.get("items", [])] == expected_p3,
        f"第 3 页排序错误: {[i.get('openid') for i in page3.get('items', [])]}",
    )
    _assert(page3.get("has_next") is False, "第 3 页 has_next 应为 false")

    page4 = fetch("/level?page=4&size=3")
    _assert(page4.get("items") == [] and page4.get("total") == SEED_TOTAL, "越界页应返回空 items")

    # 上界边界：size=50 合法，size=51 非法
    upper = fetch("/level?page=1&size=50")
    _assert(
        upper.get("size") == 50
        and len(upper.get("items", [])) == SEED_TOTAL
        and upper.get("total_pages") == 1,
        f"size=50 边界响应错误: {upper}",
    )
    for bad_path, label in (
        ("/level?page=1&size=51", "size=51 超过上界"),
        ("/level?page=1&size=0", "size=0 低于下界"),
        ("/level?page=0&size=10", "page=0 低于下界"),
        ("/level?page=abc&size=10", "page 非整数"),
    ):
        _expect_error(ctx.client.get(bad_path, headers=headers), 400, "invalid_request", label)

    filtered = fetch("/level?openid=openid-demo-005&page=1&size=10")
    _assert(
        filtered.get("total") == 1
        and len(filtered.get("items", [])) == 1
        and filtered["items"][0]["openid"] == "openid-demo-005",
        f"openid 过滤结果错误: {filtered}",
    )
    unknown = fetch("/level?openid=openid-not-exist&page=1&size=10")
    _assert(
        unknown.get("items") == []
        and unknown.get("total") == 0
        and unknown.get("total_pages") == 0
        and unknown.get("has_next") is False,
        f"未知 openid 应返回空分页: {unknown}",
    )
    return _outcome(
        "check_3_pagination",
        "3 页排序、分页元数据、openid 过滤、size=50/51 边界与 4 类非法参数均符合契约",
        {"pages_verified": 3, "boundary_size": 50, "invalid_cases": 4},
    )


# ---------------------------------------------------------------------------
# 检查 4：幂等同步（功能 3）
# ---------------------------------------------------------------------------
def run_check_4_idempotency(ctx: Context) -> CheckOutcome:
    headers = ctx.headers()
    key = "idem-check-001"
    body = {"openid": "openid-sync-001", "level": "gold", "points": 777}

    missing_key = ctx.client.post_json("/sync", body, headers=headers)
    _expect_error(
        missing_key, 400, "idempotency_key_required", "POST /sync 缺少 Idempotency-Key"
    )
    blank_key = ctx.client.post_json(
        "/sync", body, headers={**headers, "Idempotency-Key": "   "}
    )
    _expect_error(
        blank_key, 400, "idempotency_key_required", "POST /sync 空白 Idempotency-Key"
    )

    first = ctx.client.post_json(
        "/sync", body, headers={**headers, "Idempotency-Key": key}
    )
    first_body = _expect_status(first, 200, "首次 POST /sync")
    _assert(
        first_body.get("status") == "synced"
        and first_body.get("replayed") is False
        and first_body.get("created") is True,
        f"首次同步响应字段错误: {first_body}",
    )
    first_member = first_body.get("member") or {}
    _assert(
        first_member.get("openid") == "openid-sync-001"
        and first_member.get("points") == 777,
        f"首次同步 member 字段错误: {first_member}",
    )

    # 相同 key + 相同载荷（键顺序不同）应重放，且不产生第二次写入
    replay_payload = {"points": 777, "level": "gold", "openid": "openid-sync-001"}
    replay = ctx.client.post_json(
        "/sync", replay_payload, headers={**headers, "Idempotency-Key": key}
    )
    replay_body = _expect_status(replay, 200, "重放 POST /sync")
    _assert(
        replay_body.get("replayed") is True
        and replay_body.get("status") == "synced"
        and replay_body.get("member") == first_member,
        f"幂等重放响应错误: {replay_body}",
    )
    stored_rows = _sqlite_scalar(
        ctx.db_path, "SELECT COUNT(*) FROM idempotency_keys WHERE key = ?", (key,)
    )
    _assert(stored_rows == 1, f"幂等键 {key} 应只有 1 行，实际 {stored_rows}")

    # 相同 key + 不同载荷应 409，且不改会员记录
    conflict = ctx.client.post_json(
        "/sync",
        {"openid": "openid-sync-001", "level": "gold", "points": 888},
        headers={**headers, "Idempotency-Key": key},
    )
    _expect_error(
        conflict, 409, "idempotency_key_conflict", "同 key 不同载荷"
    )
    after_conflict = _expect_status(
        ctx.client.get("/level?openid=openid-sync-001&page=1&size=10", headers=headers),
        200,
        "冲突后查询会员",
    )
    _assert(
        after_conflict["items"][0]["points"] == 777,
        f"冲突请求不应修改会员数据: {after_conflict}",
    )

    # 新 key 执行新的同步（更新同一会员而非新增行）
    second_key = "idem-check-002"
    second = ctx.client.post_json(
        "/sync",
        {"openid": "openid-sync-001", "level": "platinum", "points": 1200},
        headers={**headers, "Idempotency-Key": second_key},
    )
    second_body = _expect_status(second, 200, "新 key POST /sync")
    _assert(
        second_body.get("replayed") is False
        and second_body.get("created") is False
        and (second_body.get("member") or {}).get("id") == first_member.get("id")
        and second_body["member"]["points"] == 1200,
        f"新 key 更新响应错误: {second_body}",
    )
    rows_second = _sqlite_scalar(
        ctx.db_path,
        "SELECT COUNT(*) FROM idempotency_keys WHERE key = ?",
        (second_key,),
    )
    _assert(rows_second == 1, f"幂等键 {second_key} 应只有 1 行，实际 {rows_second}")
    return _outcome(
        "check_4_idempotency",
        "缺 key 400、首次写入、同 key 同载荷重放且表内 1 行、同 key 异载荷 409、新 key 更新",
        {
            "idempotency_keys": [key, second_key],
            "replay_member_unchanged": True,
            "conflict_status": 409,
        },
    )


# ---------------------------------------------------------------------------
# 检查 5：小程序页面 ↔ 接口联调（功能 4，交互）
# ---------------------------------------------------------------------------
def run_check_5_ui_bridge(ctx: Context) -> CheckOutcome:
    openid = "openid-demo-002"
    token = ctx.token()
    harness = mock_client.run_ui_bridge_harness(ctx.root, openid, token)

    nav_calls = harness.get("navigateCalls") or []
    _assert(nav_calls, "member.js onQuery 未调用 wx.navigateTo")
    nav_url = nav_calls[0].get("url")
    _assert(isinstance(nav_url, str) and nav_url, f"navigateTo.url 为空: {nav_calls[0]}")
    nav_path, nav_query = extract_path_and_query(nav_url)
    _assert(
        nav_path == "/pages/level/level",
        f"member.js 跳转路径应为 /pages/level/level，实际 {nav_path}",
    )
    _assert(
        nav_query.get("openid") == [openid],
        f"member.js 跳转未携带 openid={openid}: {nav_url}",
    )

    request_calls = harness.get("requestCalls") or []
    _assert(request_calls, "level.js 未通过 utils/request.js 发起 wx.request")
    request_call = request_calls[0]
    method = str(request_call.get("method") or "GET").upper()
    _assert(method == "GET", f"level.js 请求方法应为 GET，实际 {method}")
    req_url = request_call.get("url")
    _assert(isinstance(req_url, str) and req_url, f"wx.request.url 为空: {request_call}")
    req_path, req_query = extract_path_and_query(req_url)
    _assert(req_path == "/level", f"level.js 请求路径应为 /level，实际 {req_path}")
    _assert(
        req_query.get("openid") == [openid],
        f"level.js 请求缺少 openid={openid}: {req_url}",
    )
    _assert(req_query.get("page") == ["1"], f"level.js page 默认应为 1: {req_url}")
    _assert(req_query.get("size") == ["10"], f"level.js size 默认应为 10: {req_url}")

    raw_headers = request_call.get("header") or {}
    auth_value = None
    for header_name, header_value in raw_headers.items():
        if str(header_name).lower() == "authorization":
            auth_value = header_value
            break
    _assert(
        isinstance(auth_value, str)
        and auth_value.startswith("Bearer ")
        and len(auth_value) > len("Bearer "),
        f"level.js 请求未携带 Authorization: Bearer，实际请求头 {raw_headers}",
    )

    if harness.get("mode") == "node":
        level_data = harness.get("levelData") or {}
        level_items = level_data.get("items") or []
        _assert(
            isinstance(level_items, list)
            and len(level_items) == 1
            and level_items[0].get("openid") == openid,
            f"level.js 未把响应 items 绑定到页面 data: {level_data}",
        )

    # 用页面实际发出的路径 + 请求头回放真实后端，完成页面→接口闭环断言
    parsed_url = urllib.parse.urlsplit(req_url)
    live_path = parsed_url.path + (("?" + parsed_url.query) if parsed_url.query else "")
    live_headers = {str(k): str(v) for k, v in raw_headers.items()}
    live = ctx.client.get(live_path, headers=live_headers)
    live_body = _expect_status(live, 200, "回放页面请求 GET /level")
    live_items = live_body.get("items") or []
    _assert(
        len(live_items) == 1 and live_items[0].get("openid") == openid,
        f"页面请求回放结果不正确: {live_body}",
    )
    return _outcome(
        "check_5_ui_bridge",
        f"member.js 跳转 {nav_path}?openid={openid}；level.js 携带 Bearer 请求 {live_path} 并回放 200",
        {
            "mode": harness.get("mode"),
            "navigate_url": nav_url,
            "request_path": req_path,
            "authorization": "Bearer <redacted>",
            "live_status": 200,
        },
    )


# ---------------------------------------------------------------------------
# 检查 6：回归（2 个回归用例）
# ---------------------------------------------------------------------------
def run_check_6_regression_contracts(ctx: Context) -> CheckOutcome:
    headers = ctx.headers()

    # 回归用例 A：公开健康检查 + 输入校验 + 未知 openid 分页空结果
    health = ctx.client.get("/health")
    health_body = _expect_status(health, 200, "回归 A: GET /health")
    _assert(health_body == SERVICE_HEALTH, f"回归 A: /health 响应变化: {health_body}")

    unknown = _expect_status(
        ctx.client.get("/level?openid=openid-not-exist&page=1&size=10", headers=headers),
        200,
        "回归 A: 未知 openid",
    )
    _assert(
        unknown.get("items") == []
        and unknown.get("total") == 0
        and unknown.get("total_pages") == 0,
        f"回归 A: 未知 openid 响应变化: {unknown}",
    )
    for path in (
        "/level?page=0&size=10",
        "/level?page=1&size=0",
        "/level?page=1&size=51",
        "/level?page=abc&size=10",
    ):
        _expect_error(
            ctx.client.get(path, headers=headers), 400, "invalid_request", f"回归 A: {path}"
        )
    invalid_syncs = [
        ({"openid": "openid-sync-reg", "level": "gold", "points": 10}, {}, "缺少 key"),
        (
            {"openid": "", "level": "gold", "points": 10},
            {"Idempotency-Key": "reg-invalid-1"},
            "空 openid",
        ),
        (
            {"openid": "openid-sync-reg", "level": "", "points": 10},
            {"Idempotency-Key": "reg-invalid-2"},
            "空 level",
        ),
        (
            {"openid": "openid-sync-reg", "level": "gold", "points": -1},
            {"Idempotency-Key": "reg-invalid-3"},
            "负 points",
        ),
        (
            {"openid": "openid-sync-reg", "level": "gold", "points": "100"},
            {"Idempotency-Key": "reg-invalid-4"},
            "非整数 points",
        ),
        (
            {"openid": "openid-sync-reg", "level": "gold", "points": True},
            {"Idempotency-Key": "reg-invalid-5"},
            "布尔 points",
        ),
    ]
    for payload, extra_headers, label in invalid_syncs:
        expected_code = (
            "idempotency_key_required" if label == "缺少 key" else "invalid_request"
        )
        _expect_error(
            ctx.client.post_json("/sync", payload, headers={**headers, **extra_headers}),
            400,
            expected_code,
            f"回归 A: /sync {label}",
        )

    # 回归用例 B：/sync upsert 更新同一行、不产生重复行、不破坏既有会员
    baseline = _expect_status(
        ctx.client.get("/level?openid=openid-demo-004&page=1&size=10", headers=headers),
        200,
        "回归 B: 既有会员基线",
    )
    _assert(
        baseline.get("total") == 1 and baseline["items"][0]["points"] == 1320,
        f"回归 B: 既有会员数据异常: {baseline}",
    )
    created = _expect_status(
        ctx.client.post_json(
            "/sync",
            {"openid": "openid-sync-reg", "level": "silver", "points": 500},
            headers={**headers, "Idempotency-Key": "reg-key-1"},
        ),
        200,
        "回归 B: 新建会员",
    )
    _assert(created.get("created") is True, f"回归 B: 首次应 created=true: {created}")
    created_id = created["member"]["id"]

    updated = _expect_status(
        ctx.client.post_json(
            "/sync",
            {"openid": "openid-sync-reg", "level": "gold", "points": 650},
            headers={**headers, "Idempotency-Key": "reg-key-2"},
        ),
        200,
        "回归 B: 更新会员",
    )
    _assert(
        updated.get("created") is False
        and updated["member"]["id"] == created_id
        and updated["member"]["level"] == "gold"
        and updated["member"]["points"] == 650,
        f"回归 B: upsert 应更新同一行: {updated}",
    )
    filtered = _expect_status(
        ctx.client.get("/level?openid=openid-sync-reg&page=1&size=10", headers=headers),
        200,
        "回归 B: 过滤新会员",
    )
    _assert(
        filtered.get("total") == 1
        and len(filtered["items"]) == 1
        and filtered["items"][0]["id"] == created_id
        and filtered["items"][0]["points"] == 650,
        f"回归 B: upsert 后应只有一行: {filtered}",
    )
    preserved = _expect_status(
        ctx.client.get("/level?openid=openid-demo-004&page=1&size=10", headers=headers),
        200,
        "回归 B: 更新后既有会员",
    )
    _assert(
        preserved["total"] == 1 and preserved["items"][0]["points"] == 1320,
        f"回归 B: 更新新会员影响了既有数据: {preserved}",
    )
    return _outcome(
        "check_6_regression_contracts",
        "回归 A（健康检查/参数校验/未知 openid）与回归 B（upsert 同一行且不破坏既有会员）均通过",
        {
            "regression_cases": 2,
            "invalid_sync_cases": len(invalid_syncs),
            "upsert_member_id": created_id,
        },
    )


# ---------------------------------------------------------------------------
# 检查 7：变异杀死率
# ---------------------------------------------------------------------------
def _apply_edits(path: Path, edits: list[tuple[Any, ...]]) -> None:
    text = path.read_text(encoding="utf-8")
    for edit in edits:
        old, new = edit[0], edit[1]
        is_regex = len(edit) > 2 and bool(edit[2])
        if is_regex:
            text, count = re.subn(old, new, text, count=1, flags=re.S)
            if count != 1:
                raise RuntimeError(f"变异补丁(regex)未命中 {path.name}: {old[:80]!r}")
        else:
            if old not in text:
                raise RuntimeError(f"变异补丁未命中 {path.name}: {old[:80]!r}")
            text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")


MUTANTS: list[dict[str, Any]] = [
    {
        "name": "m1_auth_bypass",
        "description": "去掉 Bearer 鉴权（_require_auth 直接返回伪造 payload）",
        "file": "server/member_api.py",
        "edits": [
            (
                r"def _require_auth\(request: Request\) -> dict:\n.*?\n    return payload\n",
                'def _require_auth(request: Request) -> dict:\n    return {"sub": "mutant"}\n',
                True,
            )
        ],
        "check": run_check_2_bearer_auth,
    },
    {
        "name": "m2_pagination_empty",
        "description": "分页查询恒返回空列表",
        "file": "server/member_api.py",
        "edits": [
            (
                "items, total = _query_members(conn, openid_filter, page_value, size_value)",
                "items, total = [], 0",
            )
        ],
        "check": run_check_3_pagination,
    },
    {
        "name": "m3_drop_idempotency",
        "description": "去掉幂等键查重与落库",
        "file": "server/member_api.py",
        "edits": [
            ("replay = _load_replay(conn, idem_key, request_hash)", "replay = None"),
            (
                "        _save_idempotency(conn, idem_key, request_hash, response)",
                "        pass",
            ),
        ],
        "check": run_check_4_idempotency,
    },
    {
        "name": "m4_ui_missing_openid",
        "description": "member.js 跳转路径丢掉 openid 参数",
        "file": "miniprogram/pages/member/member.js",
        "edits": [
            (
                "url: '/pages/level/level?openid=' + encodeURIComponent(openid),",
                "url: '/pages/level/level',",
            )
        ],
        "check": run_check_5_ui_bridge,
    },
    {
        "name": "m5_ui_missing_auth_header",
        "description": "utils/request.js 丢弃 Authorization 请求头",
        "file": "miniprogram/utils/request.js",
        "edits": [
            (
                "const header = Object.assign({}, authHeader(), opts.headers || {});",
                "const header = Object.assign({}, opts.headers || {});",
            )
        ],
        "check": run_check_5_ui_bridge,
    },
]


def _run_baseline_functional_checks(baseline_root: Path, db_path: Path) -> None:
    checks = [
        run_check_2_bearer_auth,
        run_check_3_pagination,
        run_check_4_idempotency,
        run_check_5_ui_bridge,
        run_check_6_regression_contracts,
    ]
    with ServerProcess(baseline_root, db_path) as server:
        ctx = Context(
            candidate_root=baseline_root,
            root=baseline_root,
            db_path=db_path,
            client=MockClient(server.base_url),
        )
        for check in checks:
            check(ctx)


def run_check_7_mutation_kill_rate(
    work_dir: Path | None = None,
) -> CheckOutcome:
    with tempfile.TemporaryDirectory(
        prefix="b5-mut-", dir=str(work_dir) if work_dir else None
    ) as tmp:
        tmp_path = Path(tmp)
        baseline = materialize_candidate(mock_client.REFERENCE_DIR, tmp_path / "baseline")

        # 先确认参考解基线本身能通过全部功能/回归检查，避免“变异因环境坏而假杀死”
        _run_baseline_functional_checks(baseline, tmp_path / "baseline.db")

        killed = 0
        details: list[dict[str, Any]] = []
        for mutant in MUTANTS:
            mutant_dir = tmp_path / mutant["name"]
            shutil.copytree(baseline, mutant_dir)
            _apply_edits(mutant_dir / mutant["file"], mutant["edits"])
            db_path = tmp_path / f"{mutant['name']}.db"
            status = "SURVIVED"
            reason = ""
            try:
                with ServerProcess(mutant_dir, db_path) as server:
                    ctx = Context(
                        candidate_root=mutant_dir,
                        root=mutant_dir,
                        db_path=db_path,
                        client=MockClient(server.base_url),
                    )
                    try:
                        mutant["check"](ctx)
                    except Exception as exc:  # noqa: BLE001 - 被检查拒绝即杀死
                        status = "KILLED"
                        reason = f"{type(exc).__name__}: {str(exc)[:160]}"
            except Exception as exc:  # noqa: BLE001 - 启动失败同样视为被 verifier 拒绝
                status = "KILLED"
                reason = f"server-error: {type(exc).__name__}: {str(exc)[:160]}"
            if status == "KILLED":
                killed += 1
            details.append(
                {
                    "mutant": mutant["name"],
                    "description": mutant["description"],
                    "status": status,
                    "reason": reason,
                }
            )

        total = len(MUTANTS)
        kill_rate = killed / total
        _assert(
            kill_rate == 1.0,
            f"变异杀死率 {killed}/{total}={kill_rate:.2f} 未达 1.0: {details}",
        )
        return _outcome(
            "check_7_mutation_kill_rate",
            f"5 个变异全部被对应检查杀死，杀死率 {killed}/{total}={kill_rate:.2f}",
            {"killed": killed, "total": total, "kill_rate": kill_rate, "details": details},
        )


def _format_exception(exc: Exception) -> str:
    text = str(exc).strip() or repr(exc)
    return f"{type(exc).__name__}: {text}"


def run_all_checks(
    candidate_root: Path, work_dir: Path | None = None
) -> tuple[list[CheckOutcome], int]:
    """顺序跑完 7 条检查并返回 (outcomes, score)。全部通过才记 100 分。"""
    outcomes: list[CheckOutcome] = []
    with tempfile.TemporaryDirectory(
        prefix="b5-run-", dir=str(work_dir) if work_dir else None
    ) as tmp:
        tmp_path = Path(tmp)

        try:
            outcomes.append(run_check_1_environment_boot(candidate_root, tmp_path))
        except Exception as exc:  # noqa: BLE001
            outcomes.append(
                CheckOutcome(
                    "check_1_environment_boot", False, _format_exception(exc), {}
                )
            )

        root = materialize_candidate(candidate_root, tmp_path / "solution")
        db_path = tmp_path / "members.db"
        try:
            with ServerProcess(root, db_path) as server:
                ctx = Context(
                    candidate_root=candidate_root,
                    root=root,
                    db_path=db_path,
                    client=MockClient(server.base_url),
                )
                for name, check in (
                    ("check_2_bearer_auth", run_check_2_bearer_auth),
                    ("check_3_pagination", run_check_3_pagination),
                    ("check_4_idempotency", run_check_4_idempotency),
                    ("check_5_ui_bridge", run_check_5_ui_bridge),
                    ("check_6_regression_contracts", run_check_6_regression_contracts),
                ):
                    try:
                        outcomes.append(check(ctx))
                    except Exception as exc:  # noqa: BLE001
                        outcomes.append(
                            CheckOutcome(name, False, _format_exception(exc), {})
                        )
        except Exception as exc:  # noqa: BLE001 - 服务启动失败，2~6 全部失败
            for name in (
                "check_2_bearer_auth",
                "check_3_pagination",
                "check_4_idempotency",
                "check_5_ui_bridge",
                "check_6_regression_contracts",
            ):
                outcomes.append(
                    CheckOutcome(
                        name, False, f"服务启动失败: {_format_exception(exc)}", {}
                    )
                )

        try:
            outcomes.append(run_check_7_mutation_kill_rate(tmp_path))
        except Exception as exc:  # noqa: BLE001
            outcomes.append(
                CheckOutcome(
                    "check_7_mutation_kill_rate", False, _format_exception(exc), {}
                )
            )

    all_passed = len(outcomes) == 7 and all(outcome.passed for outcome in outcomes)
    score = 100 if all_passed else 0
    return outcomes, score


# ---------------------------------------------------------------------------
# pytest 入口：`pytest verifier/ -v --tb=short` ⇒ 7 passed
# ---------------------------------------------------------------------------
def test_check_1_environment_boot(candidate_root):
    outcome = run_check_1_environment_boot(candidate_root)
    assert outcome.passed, outcome.detail


def test_check_2_bearer_auth(ctx):
    outcome = run_check_2_bearer_auth(ctx)
    assert outcome.passed, outcome.detail


def test_check_3_pagination(ctx):
    outcome = run_check_3_pagination(ctx)
    assert outcome.passed, outcome.detail


def test_check_4_idempotency(ctx):
    outcome = run_check_4_idempotency(ctx)
    assert outcome.passed, outcome.detail


def test_check_5_ui_bridge(ctx):
    outcome = run_check_5_ui_bridge(ctx)
    assert outcome.passed, outcome.detail


def test_check_6_regression_contracts(ctx):
    outcome = run_check_6_regression_contracts(ctx)
    assert outcome.passed, outcome.detail


def test_check_7_mutation_kill_rate():
    outcome = run_check_7_mutation_kill_rate()
    assert outcome.passed, outcome.detail
