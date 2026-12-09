"""验收标准 1：tokenize / detokenize 契约、库表无明文、密钥轮换后旧数据可解密。"""

from __future__ import annotations

import json

from app.security.models import VaultEntry
from app.security.rbac import Actor, ROLE_ADMIN, ROLE_RECRUITER
from app.security.vault import VaultService


def test_tokenize_detokenize_roundtrip(session_factory, kms):
    vault = VaultService(kms, session_factory)
    result = vault.tokenize("phone", "13800138000")
    assert result["token"]
    assert result["masked"] == "138****8000"
    assert vault.detokenize(result["token"]) == "13800138000"

    name = vault.tokenize("name", "王小明")
    assert name["masked"] == "王**"
    assert vault.detokenize(name["token"]) == "王小明"


def test_db_has_no_plaintext(session_factory, kms):
    vault = VaultService(kms, session_factory)
    result = vault.tokenize("phone", "13800138000")
    with session_factory() as session:
        entry = session.query(VaultEntry).filter(VaultEntry.token == result["token"]).one()
        # 直接查表：ciphertext 是 JSON（v/n/c），不含明文
        assert "13800138000" not in entry.ciphertext
        payload = json.loads(entry.ciphertext)
        assert set(payload) == {"v", "n", "c"}
        # masked_value 也不是明文
        assert entry.masked_value == "138****8000"


def test_key_rotation_old_data_decryptable(session_factory, kms):
    vault = VaultService(kms, session_factory)
    # 用版本 1 加密
    result = vault.tokenize("phone", "13800138000")
    with session_factory() as session:
        entry = session.query(VaultEntry).filter(VaultEntry.token == result["token"]).one()
        assert json.loads(entry.ciphertext)["v"] == 1

    # 轮换到版本 2
    assert vault.rotate() == 2

    # 新数据用版本 2，旧数据仍用版本 1 解密成功
    new_result = vault.tokenize("phone", "13900139000")
    assert vault.detokenize(new_result["token"]) == "13900139000"
    assert vault.detokenize(result["token"]) == "13800138000"


def test_vault_api_tokenize_detokenize_contract(client):
    client.app.state.current_actor = Actor(role=ROLE_ADMIN, actor_id="admin-1")

    r = client.post("/api/v1/vault/tokenize", json={"type": "phone", "value": "13800138000"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["type"] == "phone"
    assert body["masked"] == "138****8000"

    r2 = client.post("/api/v1/vault/detokenize", json={"token": body["token"], "reason": "审核报名"})
    assert r2.status_code == 200, r2.text
    assert r2.json()["value"] == "13800138000"


def test_tokenize_requires_staff_role(client):
    # 审计员不能往保险箱写入
    client.app.state.current_actor = Actor(role="auditor", actor_id="aud-1")
    r = client.post("/api/v1/vault/tokenize", json={"type": "phone", "value": "13800138000"})
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
