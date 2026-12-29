"""本地临时令牌签发与校验（不依赖外部鉴权服务）。

签发格式：``base64url(payload).base64url(HMAC-SHA256)``。
密钥与 TTL 分别由 ``B5_TOKEN_SECRET`` / ``B5_TOKEN_TTL_SECONDS`` 控制。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time


class TokenError(Exception):
    """令牌缺失、格式错误、签名不合法或已过期。"""


def _secret() -> str:
    return os.environ.get("B5_TOKEN_SECRET", "dev-only-secret-change-me")


def _ttl() -> int:
    return int(os.environ.get("B5_TOKEN_TTL_SECONDS", "3600"))


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def issue_token(subject: str, ttl_seconds: int | None = None) -> dict:
    """签发临时访问令牌。"""
    subject = (subject or "").strip()
    if not subject:
        raise TokenError("subject 不能为空")
    ttl = _ttl() if ttl_seconds is None else int(ttl_seconds)
    now = int(time.time())
    payload = {"sub": subject, "iat": now, "exp": now + ttl}
    body = _b64encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    signature = _b64encode(
        hmac.new(_secret().encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    )
    return {
        "access_token": f"{body}.{signature}",
        "token_type": "bearer",
        "expires_in": ttl,
    }


def decode_token(token: str) -> dict:
    """校验签名与有效期并返回 payload；失败抛 TokenError。"""
    token = (token or "").strip()
    if not token or token.count(".") != 1:
        raise TokenError("令牌格式不正确")
    body, signature = token.split(".", 1)
    expected = _b64encode(
        hmac.new(_secret().encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    )
    if not hmac.compare_digest(signature, expected):
        raise TokenError("令牌签名不正确")
    try:
        payload = json.loads(_b64decode(body).decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 - 统一转成 TokenError
        raise TokenError("令牌内容无法解析") from exc
    if not isinstance(payload, dict) or not payload.get("sub"):
        raise TokenError("令牌缺少主体")
    if int(payload.get("exp", 0)) <= int(time.time()):
        raise TokenError("令牌已过期")
    return payload


def extract_bearer(header: str | None) -> str:
    """从 Authorization 请求头中取出 Bearer 令牌。"""
    scheme, _, token = (header or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise TokenError("缺少访问令牌")
    return token.strip()


def verify_authorization(header: str | None) -> dict:
    """校验 Authorization 请求头并返回令牌 payload。"""
    return decode_token(extract_bearer(header))
