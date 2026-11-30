"""数据分布画像（`perf_data_profile.yaml`）的加载与哈希。

⚠️ **画像纳入版本哈希**（验收 5.1 / 5.2 的前提）：生成参数一变 ⇒ 数据就变 ⇒
基线哈希就变 ⇒ ⇒ 所以 `profile_sha256` 必须进 `perf_seed_manifest.json` ⇒ ⇒
重置前校验它 ⇒ 不匹配就**拒绝清库**（而不是悄悄生成另一套数据）。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

DEFAULT_PROFILE_PATH = Path(__file__).resolve().parents[2] / "perf_data_profile.yaml"

#: 画像里必须存在的键（缺一个 ⇒ 拒绝跑 ⇒ 免得「画像不全 ⇒ 分布悄悄变了」）
REQUIRED_KEYS = (
    "profile_version",
    "seed",
    "as_of_utc",
    "date_range",
    "chunk_per_doc",
    "expected_counts",
    "distribution",
)


class ProfileError(RuntimeError):
    """画像不合法。"""


@dataclass(frozen=True)
class Profile:
    """数据分布画像。"""

    path: Path
    sha256: str
    data: dict[str, Any]

    # —— 常用字段的快捷访问 ——
    @property
    def seed(self) -> int:
        return int(self.data["seed"])

    @property
    def as_of_utc(self) -> str:
        return str(self.data["as_of_utc"])

    @property
    def chunk_per_doc(self) -> int:
        return int(self.data["chunk_per_doc"])

    @property
    def expected_counts(self) -> dict[str, int]:
        return {k: int(v) for k, v in self.data["expected_counts"].items()}

    @property
    def distribution(self) -> dict[str, Any]:
        return self.data["distribution"]

    @property
    def date_start(self) -> str:
        return str(self.data["date_range"]["start"])

    @property
    def date_end(self) -> str:
        return str(self.data["date_range"]["end"])


def sha256_file(path: str | Path) -> str:
    """文件的 sha256（十六进制）⇒ 与 `sha256sum` 的输出一致。"""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_profile(path: str | Path | None = None) -> Profile:
    """加载画像并校验必填键。"""
    p = Path(path) if path else DEFAULT_PROFILE_PATH
    if not p.exists():
        raise ProfileError(f"画像文件不存在：{p}")
    raw = p.read_bytes()
    data = yaml.safe_load(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ProfileError(f"画像文件不是映射结构：{p}")
    missing = [k for k in REQUIRED_KEYS if k not in data]
    if missing:
        raise ProfileError(f"画像缺少必填键：{missing}")
    counts = data["expected_counts"]
    if not isinstance(counts, dict) or not counts:
        raise ProfileError("画像的 expected_counts 必须是非空映射")
    # 文档切片数必须等于 文档数 × chunk_per_doc（验收要求切片**精确** 100000）
    docs = int(counts.get("knowledge_documents", 0))
    chunks = int(counts.get("document_chunks", 0))
    if docs * int(data["chunk_per_doc"]) != chunks:
        raise ProfileError(
            f"画像自相矛盾：knowledge_documents({docs}) × chunk_per_doc"
            f"({data['chunk_per_doc']}) ≠ document_chunks({chunks})"
        )
    return Profile(path=p, sha256=hashlib.sha256(raw).hexdigest(), data=data)
