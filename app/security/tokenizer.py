"""字段级 AES-256-GCM 加解密原语。

密钥版本（v）随密文一起存储 ⇒ 密钥轮换后，旧数据仍能用旧版本密钥解密。
明文一律按 UTF-8 编码；密文/ nonce 用 hex 存放，方便直接查表核对「库表无明文」。
"""

from __future__ import annotations

import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# AES-256-GCM 要求 32 字节密钥
KEY_LEN = 32


def validate_key(key: bytes) -> bytes:
    if len(key) != KEY_LEN:
        raise ValueError(f"AES-256-GCM 密钥必须为 {KEY_LEN} 字节，实际 {len(key)} 字节")
    return key


def encrypt_field(plain: str, key: bytes, version: int) -> dict:
    """加密一个字段，返回 {v, n, c}（版本、nonce、密文，均 hex/整数）。"""
    key = validate_key(key)
    nonce = os.urandom(12)
    ciphertext = AESGCM(key).encrypt(nonce, plain.encode("utf-8"), None)
    return {"v": version, "n": nonce.hex(), "c": ciphertext.hex()}


def decrypt_field(payload: dict, key: bytes) -> str:
    """解密 encrypt_field 的输出；密钥版本由调用方（保险箱）先解析出来。"""
    key = validate_key(key)
    plain = AESGCM(key).decrypt(
        bytes.fromhex(payload["n"]),
        bytes.fromhex(payload["c"]),
        None,
    )
    return plain.decode("utf-8")
