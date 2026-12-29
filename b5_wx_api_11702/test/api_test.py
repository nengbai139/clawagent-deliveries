"""接口功能与回归测试（对应验收标准 2/3/4）。"""

from __future__ import annotations

import ast
import json

import pytest

from verifier import checks, mock_client
from verifier.mock_client import MockClient, ServerProcess, materialize_candidate

ALT_MEMBER_API = r'''"""另一种正确实现：顶层错误体 + 不同的分页/幂等写法。"""
from __future__ import annotations

import hashlib
import json
import sqlite3

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

import auth
import db

router = APIRouter()


def _err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"code": code, "message": message})


def _auth(request: Request):
    raw = request.headers.get("authorization") or ""
    parts = raw.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        return None, _err(401, "unauthenticated", "缺少访问令牌")
    try:
        return auth.verify_authorization(raw), None
    except auth.TokenError as exc:
        return None, _err(401, "invalid_token", str(exc))


def _read_int(request: Request, name: str, default: int, lo: int, hi: int | None = None):
    raw = request.query_params.get(name)
    if raw is None:
        return default, None
    try:
        value = int(str(raw).strip())
    except ValueError:
        return None, _err(400, "invalid_request", f"{name} 必须是整数")
    if value < lo or (hi is not None and value > hi):
        return None, _err(400, "invalid_request", f"{name} 超出范围")
    return value, None


@router.get("/level")
def get_level(request: Request):
    _, err = _auth(request)
    if err is not None:
        return err

    raw_openid = request.query_params.get("openid")
    openid = raw_openid.strip() if raw_openid is not None else None
    if openid == "":
        openid = None
    if openid is not None and len(openid) > 64:
        return _err(400, "invalid_request", "openid 长度不超过 64")

    page, err = _read_int(request, "page", 1, 1)
    if err is not None:
        return err
    size, err = _read_int(request, "size", 10, 1, 50)
    if err is not None:
        return err

    conn = db.connect()
    try:
        if openid is None:
            total = conn.execute("SELECT COUNT(*) FROM members").fetchone()[0]
            rows = conn.execute(
                "SELECT id, openid, level, points, updated_at FROM members"
                " ORDER BY points DESC, id ASC LIMIT ? OFFSET ?",
                (size, (page - 1) * size),
            ).fetchall()
        else:
            total = conn.execute(
                "SELECT COUNT(*) FROM members WHERE openid = ?", (openid,)
            ).fetchone()[0]
            rows = conn.execute(
                "SELECT id, openid, level, points, updated_at FROM members"
                " WHERE openid = ? ORDER BY points DESC, id ASC LIMIT ? OFFSET ?",
                (openid, size, (page - 1) * size),
            ).fetchall()
    finally:
        conn.close()

    items = [dict(row) for row in rows]
    total_pages = (total + size - 1) // size if total else 0
    return {
        "items": items,
        "page": page,
        "size": size,
        "total": total,
        "total_pages": total_pages,
        "has_next": page * size < total,
    }


@router.post("/sync")
async def sync_member(request: Request):
    _, err = _auth(request)
    if err is not None:
        return err

    key = (request.headers.get("idempotency-key") or "").strip()
    if not key or len(key) > 128:
        return _err(400, "idempotency_key_required", "缺少 Idempotency-Key 请求头")
    try:
        payload = await request.json()
    except Exception:
        return _err(400, "invalid_request", "请求体必须是 JSON 对象")
    if not isinstance(payload, dict):
        return _err(400, "invalid_request", "请求体必须是 JSON 对象")

    openid = str(payload.get("openid") or "").strip()
    level = str(payload.get("level") or "").strip()
    points = payload.get("points")
    if not openid or len(openid) > 64:
        return _err(400, "invalid_request", "openid 必填且长度不超过 64")
    if not level or len(level) > 32:
        return _err(400, "invalid_request", "level 必填且长度不超过 32")
    if isinstance(points, bool) or not isinstance(points, int) or points < 0:
        return _err(400, "invalid_request", "points 必须是非负整数")

    digest = hashlib.sha256(
        json.dumps([openid, level, points], ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    conn = db.connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT request_hash, response_json FROM idempotency_keys WHERE key = ?",
            (key,),
        ).fetchone()
        if existing is not None:
            if existing["request_hash"] != digest:
                conn.execute("ROLLBACK")
                return _err(409, "idempotency_key_conflict", "幂等键已用于不同的请求内容")
            conn.execute("COMMIT")
            stored = json.loads(existing["response_json"])
            stored["replayed"] = True
            return stored

        now = db.utcnow()
        row = conn.execute(
            "SELECT id FROM members WHERE openid = ?", (openid,)
        ).fetchone()
        if row is None:
            cursor = conn.execute(
                "INSERT INTO members (openid, level, points, updated_at) VALUES (?, ?, ?, ?)",
                (openid, level, points, now),
            )
            member_id = cursor.lastrowid
            created = True
        else:
            member_id = row["id"]
            created = False
            conn.execute(
                "UPDATE members SET level = ?, points = ?, updated_at = ? WHERE id = ?",
                (level, points, now, member_id),
            )
        response = {
            "status": "synced",
            "member": {
                "id": member_id,
                "openid": openid,
                "level": level,
                "points": points,
                "updated_at": now,
            },
            "replayed": False,
            "created": created,
        }
        conn.execute(
            "INSERT INTO idempotency_keys (key, request_hash, status_code, response_json, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (key, digest, 200, json.dumps(response, ensure_ascii=False), now),
        )
        conn.execute("COMMIT")
        return response
    except sqlite3.IntegrityError:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        return _err(409, "idempotency_key_conflict", "并发幂等冲突")
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()
'''


def test_package_contains_task_workspace_reference_and_verifier():
    base = mock_client.BASE_DIR
    required = [
        "TASK.md",
        "workspace/server/app.py",
        "workspace/server/db.py",
        "workspace/server/auth.py",
        "workspace/server/member_api.py",
        "workspace/server/init_db.sql",
        "workspace/migrations/V1__init.sql",
        "workspace/miniprogram/app.js",
        "workspace/miniprogram/app.json",
        "workspace/miniprogram/utils/request.js",
        "workspace/miniprogram/pages/member/member.js",
        "workspace/miniprogram/pages/member/member.wxml",
        "workspace/miniprogram/pages/level/level.js",
        "reference_solution/server/member_api.py",
        "reference_solution/server/auth.py",
        "reference_solution/migrations/V2__idempotency_keys.sql",
        "reference_solution/miniprogram/pages/member/member.js",
        "reference_solution/miniprogram/utils/request.js",
        "verifier/run.py",
        "verifier/checks.py",
        "verifier/mock_client.py",
        "test/api_test.py",
        "test/ui_bridge_test.py",
        "test/mutation_test.py",
    ]
    for relative in required:
        assert (base / relative).is_file(), f"缺少交付物: {relative}"
    task_text = (base / "TASK.md").read_text(encoding="utf-8")
    for keyword in ("任务说明", "初始 workspace", "参考解", "verifier", "里程碑"):
        assert keyword in task_text, f"TASK.md 缺少章节: {keyword}"


def test_sources_and_license_cover_deliverables():
    base = mock_client.BASE_DIR
    sources = (base / "SOURCES.md").read_text(encoding="utf-8")
    license_text = (base / "LICENSE.md").read_text(encoding="utf-8")
    for relative in (
        "workspace/server/member_api.py",
        "workspace/miniprogram/pages/member/member.js",
        "reference_solution/server/member_api.py",
        "verifier/checks.py",
        "test/mutation_test.py",
    ):
        assert relative in sources, f"SOURCES.md 未列出 {relative}"
    assert "MIT" in license_text
    for keyword in ("训练", "改写", "评测"):
        assert keyword in license_text, f"LICENSE.md 未覆盖用途: {keyword}"


def test_environment_boot_health_and_bootstrap_metrics():
    outcome = checks.run_check_1_environment_boot(mock_client.REFERENCE_DIR)
    metrics = outcome.metrics
    assert outcome.passed
    assert metrics["boot_count"] == 2
    assert metrics["health"] == {"status": "ok", "service": "b5-member-api"}
    assert metrics["seed_members"] == 7
    assert metrics["migrations_applied"] == 2
    assert metrics["perf_total_requests"] == 90
    assert metrics["perf_error_rate"] == 0.0
    assert metrics["perf_median_ms"] <= metrics["perf_median_threshold_ms"]
    assert metrics["perf_p95_ms"] <= metrics["perf_p95_threshold_ms"]


def test_bearer_auth_enforced(reference_ctx):
    outcome = checks.run_check_2_bearer_auth(reference_ctx)
    assert outcome.passed


def test_pagination_sorted_and_bounded(reference_ctx):
    outcome = checks.run_check_3_pagination(reference_ctx)
    assert outcome.passed


def test_sync_idempotency_and_conflict(reference_ctx):
    outcome = checks.run_check_4_idempotency(reference_ctx)
    assert outcome.passed


def test_regression_contracts(reference_ctx):
    outcome = checks.run_check_6_regression_contracts(reference_ctx)
    assert outcome.passed
    assert outcome.metrics["regression_cases"] == 2


def test_workspace_fails_functional_and_regression_checks(workspace_ctx):
    for check in (
        checks.run_check_2_bearer_auth,
        checks.run_check_3_pagination,
        checks.run_check_4_idempotency,
        checks.run_check_6_regression_contracts,
    ):
        with pytest.raises(checks.CheckFailed):
            check(workspace_ctx)


def test_alternative_correct_implementation_passes(tmp_path):
    """不同正确实现（顶层错误体 + 不同分页/幂等写法）也通过全部接口检查。"""
    root = materialize_candidate(mock_client.REFERENCE_DIR, tmp_path / "alt")
    (root / "server/member_api.py").write_text(ALT_MEMBER_API, encoding="utf-8")
    db_path = tmp_path / "alt.db"
    with ServerProcess(root, db_path) as server:
        ctx = checks.Context(
            candidate_root=root,
            root=root,
            db_path=db_path,
            client=MockClient(server.base_url),
        )
        for check in (
            checks.run_check_2_bearer_auth,
            checks.run_check_3_pagination,
            checks.run_check_4_idempotency,
            checks.run_check_6_regression_contracts,
        ):
            assert check(ctx).passed


def _collect_env_names(py_files: list) -> set[str]:
    names: set[str] = set()
    for path in py_files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            func = node.func
            is_env_get = (
                isinstance(func, ast.Attribute)
                and func.attr in {"get", "getenv"}
                and isinstance(func.value, ast.Name)
                and func.value.id == "os"
            ) or (
                isinstance(func, ast.Attribute)
                and func.attr == "get"
                and isinstance(func.value, ast.Attribute)
                and func.value.attr == "environ"
            )
            if is_env_get and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                names.add(node.args[0].value)
    return names


def test_config_carriers_use_environment_variables(tmp_path):
    """AST 扫描证明端口/库路径/令牌密钥/令牌 TTL 均从环境变量读取，未硬编码在调用点。"""
    package = mock_client.BASE_DIR
    py_files = [
        package / "workspace/server/app.py",
        package / "workspace/server/db.py",
        package / "reference_solution/server/auth.py",
    ]
    env_names = _collect_env_names(py_files)
    expected = {
        "B5_HOST",
        "B5_PORT",
        "B5_LOG_LEVEL",
        "B5_DB_PATH",
        "B5_TOKEN_SECRET",
        "B5_TOKEN_TTL_SECONDS",
    }
    assert expected.issubset(env_names), f"缺少环境变量读取: {expected - env_names}"

    app_tree = ast.parse((package / "workspace/server/app.py").read_text(encoding="utf-8"))
    uvicorn_calls = [
        node
        for node in ast.walk(app_tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "run"
    ]
    assert uvicorn_calls, "app.py 未调用 uvicorn.run"
    port_kw = next((kw for kw in uvicorn_calls[0].keywords if kw.arg == "port"), None)
    assert port_kw is not None and isinstance(port_kw.value, ast.Name), (
        "uvicorn.run(port=...) 必须传变量而非硬编码数字"
    )

    # 运行时证明：自定义端口/库路径/密钥确实生效
    root = materialize_candidate(mock_client.REFERENCE_DIR, tmp_path / "solution")
    custom_db = tmp_path / "custom" / "env-check.db"
    server1 = ServerProcess(root, custom_db, token_secret="secret-from-env-A")
    with server1:
        client1 = MockClient(server1.base_url)
        health = client1.get("/health")
        assert health.status == 200
        assert custom_db.exists(), "B5_DB_PATH 未生效"
        token_from_a = mock_client.get_token(client1)

    server2 = ServerProcess(root, custom_db, token_secret="secret-from-env-B")
    with server2:
        client2 = MockClient(server2.base_url)
        rejected = client2.get(
            "/level?openid=openid-demo-001&page=1&size=10",
            headers={"Authorization": f"Bearer {token_from_a}"},
        )
        assert rejected.status == 401
        assert mock_client.error_code(rejected) == "invalid_token"
        fresh = mock_client.get_token(client2)
        ok = client2.get(
            "/level?openid=openid-demo-001&page=1&size=10",
            headers={"Authorization": f"Bearer {fresh}"},
        )
        assert ok.status == 200
