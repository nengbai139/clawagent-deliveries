"""验收标准 3：detokenize 无权限或未写理由时被拒，两种情况都写审计。"""

from __future__ import annotations

from sqlalchemy import select

from app.security.audit import ACTION_VAULT_DETOKENIZE_DENIED
from app.security.models import ComplianceAuditLog
from app.security.rbac import Actor, ROLE_ADMIN, ROLE_RECRUITER


def _tokenize(client, value="13800138000"):
    client.app.state.current_actor = Actor(role=ROLE_ADMIN, actor_id="admin-1")
    r = client.post("/api/v1/vault/tokenize", json={"type": "phone", "value": value})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def _denial_audit_count(db_session, token):
    rows = db_session.execute(
        select(ComplianceAuditLog).where(
            ComplianceAuditLog.action == ACTION_VAULT_DETOKENIZE_DENIED,
            ComplianceAuditLog.target_id == token,
        )
    ).scalars().all()
    return len(rows)


def test_detokenize_without_reason_rejected_and_audited(client, db_session):
    token = _tokenize(client)
    client.app.state.current_actor = Actor(role=ROLE_ADMIN, actor_id="admin-1")

    r = client.post("/api/v1/vault/detokenize", json={"token": token, "reason": "   "})
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "reason_required"
    assert _denial_audit_count(db_session, token) == 1


def test_detokenize_without_permission_rejected_and_audited(client, db_session):
    token = _tokenize(client)
    # 招聘专员：无完整信息查看权限
    client.app.state.current_actor = Actor(role=ROLE_RECRUITER, actor_id="recruiter-1", scope_city="北京")

    r = client.post("/api/v1/vault/detokenize", json={"token": token, "reason": "查看报名"})
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    assert _denial_audit_count(db_session, token) == 1


def test_detokenize_with_approval_allows(client, db_session):
    token = _tokenize(client)
    # 非管理员，但审批通过查看完整信息
    client.app.state.current_actor = Actor(
        role=ROLE_RECRUITER, actor_id="recruiter-2", scope_city="北京", full_info_approved=True
    )
    r = client.post("/api/v1/vault/detokenize", json={"token": token, "reason": "审批通过"})
    assert r.status_code == 200, r.text
    assert r.json()["value"] == "13800138000"
