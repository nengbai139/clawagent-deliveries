"""账号密码登录接口测试（订单 #2949）。

覆盖四条验收标准 + 边界（403 / 423 / 清零 / 改密分支 / 生产免二次验证禁用）。
全部使用虚构账号，密码为随机字符串，不出现任何真实个人信息。
"""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import inspect, select

from app.iam.models import AuthEvent, STATUS_DISABLED, STATUS_LOCKED

ORG = "org-001"
GOOD_PASSWORD = "correct-horse-battery"
WRONG_PASSWORD = "definitely-wrong-password"


def login(client: TestClient, login_name: str, password: str, org_code: str = ORG):
    return client.post(
        "/api/iam/auth/login",
        json={"org_code": org_code, "login_name": login_name, "password": password},
    )


def consume(client: TestClient, challenge_id: str):
    return client.post(
        "/api/iam/auth/challenge/consume", json={"challenge_id": challenge_id}
    )


def unique_login_name(prefix: str = "user") -> str:
    return f"{prefix}.{uuid.uuid4().hex[:10]}"


# ====================================================== 验收标准 1：连续失败锁定
def test_lock_after_five_failures_then_423_with_remaining_seconds(
    client, make_employee
):
    """5 次错密均 401；第 6 次改用正确密码仍 423 且带 1~900 的剩余秒数。"""
    username = unique_login_name("lockee")
    make_employee(username=username, password=GOOD_PASSWORD)

    for _ in range(5):
        resp = login(client, username, WRONG_PASSWORD)
        assert resp.status_code == 401, resp.text
        assert resp.json()["message"] == "账号或密码错误"

    sixth = login(client, username, GOOD_PASSWORD)
    assert sixth.status_code == 423, sixth.text
    body = sixth.json()
    assert body["code"] == "account_temporarily_locked"
    assert isinstance(body["remaining_seconds"], int)
    assert 1 <= body["remaining_seconds"] <= 900


# ================================================ 验收标准 2：抗账号枚举（同码同文）
def test_unknown_account_and_wrong_password_return_identical_401(client, make_employee):
    """账号不存在与密码错误：状态码、错误码、文案完全一致。"""
    username = unique_login_name("exists")
    make_employee(username=username, password=GOOD_PASSWORD)

    unknown = login(client, unique_login_name("ghost"), WRONG_PASSWORD)
    wrong = login(client, username, WRONG_PASSWORD)

    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json()
    assert unknown.json() == {"code": "invalid_credentials", "message": "账号或密码错误"}
    # 两种失败都不应返回令牌或 challenge
    assert "access_token" not in unknown.json()
    assert "challenge_id" not in unknown.json()


# ==================================================== 验收标准 3：challenge 一次性
def test_challenge_is_single_use(client, make_employee, redis_client):
    """TOTP 分支的 challenge 第一次消费 200，第二次消费 401。"""
    username = unique_login_name("totp")
    make_employee(username=username, password=GOOD_PASSWORD, totp_enabled=True)

    resp = login(client, username, GOOD_PASSWORD)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["step"] == "totp_required"
    assert body["expires_in"] == 300
    challenge_id = body["challenge_id"]
    assert challenge_id
    assert redis_client.exists(f"auth:challenge:{challenge_id}") == 1

    first = consume(client, challenge_id)
    assert first.status_code == 200, first.text
    assert first.json()["step"] == "totp_required"
    assert redis_client.exists(f"auth:challenge:{challenge_id}") == 0

    second = consume(client, challenge_id)
    assert second.status_code == 401, second.text
    assert second.json()["code"] == "challenge_invalid"


# ================================================ 验收标准 4：认证事件无密码字段
def test_auth_events_record_success_and_failure_without_password(
    client, make_employee, session_factory, app
):
    """auth_events 里能查到成功与失败记录，且没有任何密码字段/明文密码。"""
    canary = "canary-password-9f8a7b6c"
    username = unique_login_name("audit")
    make_employee(username=username, password=canary)

    login(client, username, canary)              # 成功
    login(client, username, "wrong-canary")      # 失败

    # 列清单里不允许出现 password
    columns = {c["name"] for c in inspect(app.state.engine).get_columns("auth_events")}
    assert not any("password" in col.lower() for col in columns), columns
    assert columns == {
        "id", "org_id", "user_id", "event_type", "result",
        "reason_code", "ip", "user_agent", "created_at",
    }

    with session_factory() as session:
        rows = list(session.execute(select(AuthEvent)).scalars())
        results = {row.result for row in rows}
        assert "success" in results
        assert "failure" in results

        # 明文密码 canary 在整个 auth_events 表（含所有列值）中 0 命中
        dump = "|".join(str(row.__dict__) for row in rows)
        assert canary not in dump


# ========================================================== 边界：403 / 423 / 清零
def test_disabled_account_returns_403_with_correct_password(client, make_employee):
    username = unique_login_name("disabled")
    make_employee(username=username, password=GOOD_PASSWORD, status=STATUS_DISABLED)

    resp = login(client, username, GOOD_PASSWORD)
    assert resp.status_code == 403, resp.text
    assert resp.json()["code"] == "employee_not_active"


def test_locked_status_account_returns_403_with_correct_password(client, make_employee):
    username = unique_login_name("locked")
    make_employee(username=username, password=GOOD_PASSWORD, status=STATUS_LOCKED)

    resp = login(client, username, GOOD_PASSWORD)
    assert resp.status_code == 403, resp.text
    assert resp.json()["code"] == "employee_not_active"


def test_success_clears_failure_counters(client, make_employee, redis_client):
    """失败 4 次后成功登录，账号失败计数清零 ⇒ 不会在第 5 次错密后立即锁。"""
    username = unique_login_name("clears")
    emp = make_employee(username=username, password=GOOD_PASSWORD)

    for _ in range(4):
        assert login(client, username, WRONG_PASSWORD).status_code == 401

    assert login(client, username, GOOD_PASSWORD).status_code == 200
    assert redis_client.exists(f"auth:fail:{emp.id}") == 0

    # 计数已清零：再错 4 次仍未到阈值（第 5 次错密才锁）
    for _ in range(4):
        assert login(client, username, WRONG_PASSWORD).status_code == 401
    assert login(client, username, GOOD_PASSWORD).status_code == 200


def test_must_change_password_returns_challenge(client, make_employee):
    username = unique_login_name("pwdchange")
    make_employee(
        username=username, password=GOOD_PASSWORD, must_change_password=True
    )

    resp = login(client, username, GOOD_PASSWORD)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["step"] == "password_change_required"
    assert body["challenge_id"]
    assert "access_token" not in body


def test_direct_token_allowed_in_dev(client, make_employee):
    username = unique_login_name("direct")
    make_employee(username=username, password=GOOD_PASSWORD)

    resp = login(client, username, GOOD_PASSWORD)
    assert resp.status_code == 200, resp.text
    assert "access_token" in resp.json()


def test_direct_token_forbidden_when_flag_off(
    settings, engine, redis_client, provider, make_employee
):
    """免二次验证被禁用时，未启用 TOTP 的账号 ⇒ 403 mfa_required（fail-closed）。"""
    from app.main import create_app

    no_direct = settings.with_overrides(login_allow_direct_token=False)
    app = create_app(
        settings=no_direct, engine=engine, redis_client=redis_client, providers=[provider]
    )
    username = unique_login_name("nodirect")
    with app.state.session_factory() as session:
        from app.iam.models import Employee
        from app.iam.auth.passwords import hash_password

        session.add(
            Employee(
                org_id=ORG,
                username=username,
                display_name="虚构员工",
                password_hash=hash_password(GOOD_PASSWORD, iterations=1000),
                created_by="test",
            )
        )
        session.commit()

    with TestClient(app) as c:
        resp = login(c, username, GOOD_PASSWORD)
    assert resp.status_code == 403, resp.text
    assert resp.json()["code"] == "mfa_required"


def test_ip_rate_limit_after_twenty_failures(client, make_employee):
    """同一 IP 20 次失败后，第 21 次（无论账号是否存在）限流 423。"""
    # 用不同的「不存在」账号，只累加 IP 计数、不触发账号锁
    for _ in range(20):
        resp = login(client, unique_login_name("ipbomb"), WRONG_PASSWORD)
        assert resp.status_code == 401

    blocked = login(client, unique_login_name("ipbomb"), WRONG_PASSWORD)
    assert blocked.status_code == 423, blocked.text
    assert blocked.json()["code"] == "ip_rate_limited"
    assert 1 <= blocked.json()["remaining_seconds"] <= 600


def test_distinct_ips_have_independent_counters(
    settings, engine, redis_client, provider
):
    """可信代理声明后，不同 X-Forwarded-For 的失败计数互不影响。"""
    from app.main import create_app

    trust_xff = settings.with_overrides(login_trust_x_forwarded_for=True)
    app = create_app(
        settings=trust_xff, engine=engine, redis_client=redis_client, providers=[provider]
    )
    with TestClient(app) as c:
        for _ in range(5):
            resp = c.post(
                "/api/iam/auth/login",
                json={
                    "org_code": ORG,
                    "login_name": unique_login_name("x"),
                    "password": WRONG_PASSWORD,
                },
                headers={"X-Forwarded-For": "198.51.100.10"},
            )
            assert resp.status_code == 401
        # 另一个 IP 不受累加影响，仍返回 401 而非 423
        other = c.post(
            "/api/iam/auth/login",
            json={
                "org_code": ORG,
                "login_name": unique_login_name("x"),
                "password": WRONG_PASSWORD,
            },
            headers={"X-Forwarded-For": "198.51.100.99"},
        )
        assert other.status_code == 401


def test_direct_token_setting_defaults(settings):
    """免二次验证默认仅非生产允许。"""
    assert settings.with_overrides(app_env="local").direct_token_allowed is True
    assert settings.with_overrides(app_env="prod").direct_token_allowed is False
    assert settings.with_overrides(login_allow_direct_token=True).direct_token_allowed is True
