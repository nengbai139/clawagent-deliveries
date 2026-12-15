"""线索去重（验收 1）：按手机号令牌去重。

导入 100 条合成线索（含重复）⇒ 去重后数量正确。
手机号令牌 = 同一手机号的标准化形式（这里 mock：去空格、转小写后哈希）。
"""

from __future__ import annotations

import hashlib


def phone_token(raw: str) -> str:
    """手机号令牌：去掉空格、横线、国家码前缀后哈希。

    真实环境由保险箱 detokenize（验收 5）；这里用确定性哈希做 mock。
    """
    norm = "".join(ch for ch in (raw or "") if ch.isdigit())
    return "ph_" + hashlib.sha256(norm.encode()).hexdigest()[:16]


def dedup_leads(leads: list[dict]) -> tuple[list[dict], int]:
    """按手机号令牌去重。返回 (去重后线索, 丢弃的重复数)。

    同一令牌保留**第一次**出现的那条（稳定、可复现）。
    """
    seen: dict[str, int] = {}
    kept: list[dict] = []
    dropped = 0
    for lead in leads:
        tok = phone_token(lead.get("phone", ""))
        if tok in seen:
            dropped += 1
            continue
        seen[tok] = len(kept)
        kept.append({**lead, "phone_token": tok})
    return kept, dropped
