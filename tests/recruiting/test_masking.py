"""验收 5：工作台列表默认掩码；查看完整号码必须填理由并经保险箱 mock。"""

from app.recruiting.masking import VaultMock, mask_phone


def test_list_default_masks_phone():
    """列表默认不显示完整号码。"""
    assert mask_phone("13812345678") == "138****5678"
    assert mask_phone("138 1234 5678") == "138****5678"   # 带空格同样掩码


def test_short_phone_falls_back_to_asterisks():
    assert mask_phone("123") == "***"


def test_reveal_requires_reason():
    vault = VaultMock()
    vault.seed("ph_abc", "13812345678")
    import pytest
    with pytest.raises(ValueError):
        vault.reveal("ph_abc", "", "op-1")
    with pytest.raises(ValueError):
        vault.reveal("ph_abc", "   ", "op-1")


def test_reveal_requires_operator():
    vault = VaultMock()
    vault.seed("ph_abc", "13812345678")
    import pytest
    with pytest.raises(ValueError):
        vault.reveal("ph_abc", "面试需要回电", "")


def test_reveal_returns_full_and_audits():
    vault = VaultMock()
    vault.seed("ph_abc", "13812345678")
    full = vault.reveal("ph_abc", "面试回电", "staff-1")
    assert full == "13812345678"
    assert len(vault.audit) == 1
    rec = vault.audit[0]
    assert rec["reason"] == "面试回电"
    assert rec["operator"] == "staff-1"


def test_reveal_unknown_token_raises():
    vault = VaultMock()
    import pytest
    with pytest.raises(KeyError):
        vault.reveal("ph_nonexist", "reason", "op-1")
