"""安全工具库（参考解）：金额校验、bcrypt 密钥哈希、审计上下文构造。"""
from __future__ import annotations

import hashlib
import os
import re

import bcrypt

DEFAULT_BCRYPT_ROUNDS = 12
MIN_BCRYPT_ROUNDS = 10
MAX_BCRYPT_ROUNDS = 14
MAX_AMOUNT_CENTS = 10**12
_ACTION_RE = re.compile(r"^[a-z][a-z0-9_]{1,63}$")


def _bcrypt_rounds() -> int:
    """参数载体：环境变量 FIN_BCRYPT_ROUNDS（默认 12，允许 10..14）。每次调用读取，无需改代码。"""
    raw = os.environ.get("FIN_BCRYPT_ROUNDS", str(DEFAULT_BCRYPT_ROUNDS))
    try:
        rounds = int(raw)
    except ValueError as exc:
        raise ValueError("FIN_BCRYPT_ROUNDS 必须是整数") from exc
    if not (MIN_BCRYPT_ROUNDS <= rounds <= MAX_BCRYPT_ROUNDS):
        raise ValueError(f"FIN_BCRYPT_ROUNDS 必须在 {MIN_BCRYPT_ROUNDS}..{MAX_BCRYPT_ROUNDS}")
    return rounds


def validate_amount(amount_cents: int) -> int:
    """金额（分）必须是非负整数；bool 不算整数。"""
    if isinstance(amount_cents, bool) or not isinstance(amount_cents, int):
        raise ValueError("amount_cents 必须是整数")
    if amount_cents < 0:
        raise ValueError("amount_cents 不能为负数")
    if amount_cents > MAX_AMOUNT_CENTS:
        raise ValueError("amount_cents 超过上限")
    return amount_cents


def hash_secret(secret: str) -> str:
    """使用 bcrypt（随机盐）哈希秘密值；返回可落库的哈希串。"""
    if not isinstance(secret, str) or not secret:
        raise ValueError("secret 必须是非空字符串")
    raw = secret.encode("utf-8")
    if len(raw) > 72:
        raise ValueError("secret 超过 bcrypt 72 字节上限")
    return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=_bcrypt_rounds())).decode("ascii")


def verify_secret(secret: str, hashed: str) -> bool:
    if not isinstance(secret, str) or not isinstance(hashed, str):
        return False
    try:
        return bcrypt.checkpw(secret.encode("utf-8"), hashed.encode("ascii"))
    except (ValueError, TypeError):
        return False


def build_audit_context(action: str, actor: str, ip: str) -> dict:
    """构造非空审计字段：created_by / ip_hash（IP 单向哈希）/ action。"""
    if not isinstance(action, str) or not _ACTION_RE.match(action):
        raise ValueError("action 非法")
    if not isinstance(actor, str) or not actor.strip() or len(actor.strip()) > 128:
        raise ValueError("actor 必须是非空字符串且不超过 128 字符")
    if not isinstance(ip, str) or not ip.strip() or len(ip.strip()) > 64:
        raise ValueError("ip 必须是非空字符串")
    ip_hash = hashlib.sha256(ip.strip().encode("utf-8")).hexdigest()
    return {"created_by": actor.strip(), "ip_hash": ip_hash, "action": action}