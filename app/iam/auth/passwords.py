"""口令散列与校验（PBKDF2-HMAC-SHA256，只用标准库）。"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os

ALGORITHM = "pbkdf2_sha256"
DEFAULT_ITERATIONS = 120_000


def hash_password(password: str, *, iterations: int = DEFAULT_ITERATIONS) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return "$".join(
        [
            ALGORITHM,
            str(iterations),
            base64.b64encode(salt).decode(),
            base64.b64encode(digest).decode(),
        ]
    )


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt_b64, digest_b64 = encoded.split("$")
        if algorithm != ALGORITHM:
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), salt, int(iterations)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


# 账号不存在时也要跑一次**同等代价**的假校验，使两类失败的耗时接近，
# 外部无法用响应时间区分「账号不存在」与「密码错误」（抗账号枚举）。
# 这里用固定盐 + 默认迭代次数的假哈希，import 时算一次即可复用。
_DUMMY_PASSWORD_HASH = hash_password(
    "dummy-password-not-a-real-account", iterations=DEFAULT_ITERATIONS
)


def verify_dummy_password(password: str) -> bool:
    """账号不存在时执行的假哈希比较（永远返回 False，只用于对齐耗时）。"""
    return verify_password(password, _DUMMY_PASSWORD_HASH)
