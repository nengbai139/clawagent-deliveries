"""缺陷工具库（故意保留安全缺陷，供 Harbor 任务修复）。"""
from __future__ import annotations

import hashlib


def hash_secret(secret: str) -> str:
    """缺陷：使用无盐 SHA-256 而不是 bcrypt。"""
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def build_where_clause(acct_id: str) -> str:
    """缺陷：直接字符串拼接 WHERE 子句。"""
    return "id = '" + acct_id + "'"