"""个人信息保险箱：tokenize / detokenize 服务 + 可替换 KMS 适配层。

设计要点：
- 字段级 AES-256-GCM 加密，密钥版本（v）随密文存储 ⇒ 轮换后旧数据仍可解密；
- 密钥与数据分离：真实姓名 / 手机号**只**以密文存 `vault_entries.ciphertext`，
  `candidates.name_token / phone_token` 只存 token ⇒ 直接查表看不到明文；
- KMS 适配层可替换：LocalFileKms（本地 JSON 文件，开发 / 单测）与
  HashiCorpVaultKms（Vault 模拟，生产可换成真 Vault）。
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import threading
from pathlib import Path
from typing import Protocol

from app.security.tokenizer import decrypt_field, encrypt_field


def _b64(key: bytes) -> str:
    return base64.b64encode(key).decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"))


def _new_key() -> bytes:
    return secrets.token_bytes(32)


class KmsProvider(Protocol):
    """密钥管理接口（可替换实现：本地文件 / HashiCorp Vault / KMS）。"""

    def get_key(self, version: int) -> bytes: ...

    def current_version(self) -> int: ...

    def rotate(self) -> int: ...

    def list_versions(self) -> list[int]: ...


class LocalFileKms:
    """本地文件 KMS：密钥 JSON 文件与数据分离，支持轮换。

    文件形如：
        {"keys": {"1": "<base64 32B>", "2": "<base64 32B>"}, "current": 2}

    若文件不存在，自动生成版本 1 并写入（仅限本地开发；生产应换真 KMS）。
    """

    def __init__(self, path: str | os.PathLike) -> None:
        self._path = Path(path)
        self._lock = threading.Lock()
        if not self._path.exists():
            self._persist({"keys": {"1": _b64(_new_key())}, "current": 1})

    def _load(self) -> dict:
        with open(self._path, "r", encoding="utf-8") as fh:
            return json.load(fh)

    def _persist(self, data: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, self._path)

    def get_key(self, version: int) -> bytes:
        data = self._load()
        key = data["keys"].get(str(version))
        if key is None:
            raise KeyError(f"KMS 中不存在密钥版本 {version}")
        return _unb64(key)

    def current_version(self) -> int:
        return int(self._load()["current"])

    def rotate(self) -> int:
        with self._lock:
            data = self._load()
            nxt = int(data["current"]) + 1
            data["keys"][str(nxt)] = _b64(_new_key())
            data["current"] = nxt
            self._persist(data)
            return nxt

    def list_versions(self) -> list[int]:
        return sorted(int(v) for v in self._load()["keys"])


class HashiCorpVaultKms:
    """HashiCorp Vault 的进程内模拟（KV v2 语义）。

    生产替换：把 get_key / rotate / list_versions 接到真实 Vault KV 引擎即可，
    上层 VaultService 不改一行。构造时可注入初始密钥，便于单测复现。
    """

    def __init__(self, seed_keys: dict[int, bytes] | None = None) -> None:
        self._keys: dict[int, bytes] = dict(seed_keys or {})
        if not self._keys:
            self._keys[1] = _new_key()
        self._current = max(self._keys)

    def get_key(self, version: int) -> bytes:
        if version not in self._keys:
            raise KeyError(f"Vault 中不存在密钥版本 {version}")
        return self._keys[version]

    def current_version(self) -> int:
        return self._current

    def rotate(self) -> int:
        self._current += 1
        self._keys[self._current] = _new_key()
        return self._current

    def list_versions(self) -> list[int]:
        return sorted(self._keys)


def build_kms() -> KmsProvider:
    """按环境变量构造 KMS（可替换实现）。默认进程内 Vault 模拟，测试无副作用。"""
    backend = os.getenv("VAULT_KMS_BACKEND", "vault-mock")
    if backend == "file":
        return LocalFileKms(os.getenv("VAULT_KMS_FILE", "./vault_keys.json"))
    if backend == "vault-mock":
        return HashiCorpVaultKms()
    raise ValueError(f"未知 VAULT_KMS_BACKEND：{backend}（支持 file / vault-mock）")


def mask_value(field_type: str, value: str) -> str:
    """按契约的掩码口径生成脱敏展示值：手机号 138****8000、姓名 王**。"""
    if field_type == "phone":
        digits = "".join(ch for ch in value if ch.isdigit())
        if len(digits) >= 7:
            return digits[:3] + "****" + digits[-4:]
        return digits[:3] + "****"
    if field_type == "name":
        return value[:1] + "**" if value else "**"
    # 其它类型：只保留首尾，中间打码
    if len(value) <= 2:
        return "*" * len(value)
    return value[0] + "*" * (len(value) - 2) + value[-1]


class VaultService:
    """tokenize / detokenize 服务主体。"""

    def __init__(self, kms: KmsProvider, session_factory) -> None:
        self.kms = kms
        self.session_factory = session_factory

    def tokenize(self, field_type: str, value: str, org_id: str = "org-001") -> dict:
        from app.security.models import VaultEntry

        token = secrets.token_urlsafe(24)
        version = self.kms.current_version()
        payload = encrypt_field(value, self.kms.get_key(version), version)

        with self.session_factory() as session:
            session.add(
                VaultEntry(
                    org_id=org_id,
                    token=token,
                    field_type=field_type,
                    ciphertext=json.dumps(payload, ensure_ascii=False),
                    key_version=version,
                    masked_value=mask_value(field_type, value),
                )
            )
            session.commit()

        return {"token": token, "type": field_type, "masked": mask_value(field_type, value)}

    def detokenize(self, token: str) -> str:
        from app.security.models import VaultEntry

        with self.session_factory() as session:
            entry = session.query(VaultEntry).filter(VaultEntry.token == token).first()
            if entry is None:
                raise LookupError("token 不存在")
            payload = json.loads(entry.ciphertext)
            key = self.kms.get_key(int(payload["v"]))
            return decrypt_field(payload, key)

    def rotate(self) -> int:
        return self.kms.rotate()
