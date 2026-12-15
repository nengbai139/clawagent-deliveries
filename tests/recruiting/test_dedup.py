"""验收 1：导入 100 条合成线索（含重复），去重后数量正确。"""

from app.recruiting.dedup import dedup_leads, phone_token


def test_phone_token_normalizes_spaces_and_dashes():
    assert phone_token("138 0000 0000") == phone_token("138-0000-0000")
    assert phone_token("13800000000") == phone_token("138 0000 0000")


def test_dedup_keeps_first_and_counts_duplicates():
    leads = [
        {"phone": "13800000001", "name": "A"},
        {"phone": "138-0000-0001", "name": "A 重复"},   # 同令牌
        {"phone": "13800000002", "name": "B"},
    ]
    kept, dropped = dedup_leads(leads)
    assert dropped == 1
    assert len(kept) == 2
    assert kept[0]["name"] == "A"  # 保留第一次
    assert "phone_token" in kept[0]


def test_100_synthetic_leads_with_duplicates():
    """验收 1 原文：100 条合成线索（含重复）⇒ 去重后数量正确。"""
    leads = []
    for i in range(100):
        # 每 3 条一组：第 1 条裸号，第 2、3 条是它的空格/横线变体
        group = i // 3          # 0..33，共 34 个唯一号码
        variant = i % 3
        digits = f"138{group:08d}"   # 固定 11 位
        phone = digits if variant == 0 else (
            f"{digits[:3]} {digits[3:7]} {digits[7:]}" if variant == 1
            else f"{digits[:3]}-{digits[3:7]}-{digits[7:]}"
        )
        leads.append({"phone": phone, "name": f"lead-{i}"})
    kept, dropped = dedup_leads(leads)
    # 100 条 ⇒ 34 组唯一 ⇒ 去重后 34 条，丢弃 66 条
    assert len(kept) == 34
    assert dropped == 66
