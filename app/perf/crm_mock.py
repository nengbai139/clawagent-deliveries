"""S2-CRM 的**本地替身**（接口桩）与切换点。

依赖说明（投标方案 §3）：S2-CRM（CRM 核心对象）未合入 ⇒ 本单**不联调正式接口**
⇒ 用 `crm_core_mock.json` 定义的字段映射在本地生成 CRM 侧的字段值 ⇒ ⇒
正式接口合入后**只替换数据源适配层**（同一个 `CrmCoreProvider` Protocol 的另一个
实现）⇒ ⇒ **规模、分布、基线哈希都不变**。

⚠️ **为什么替身要真的参与生成**（而不是放个摆设 JSON）：如果生成器绕过替身
直接造数据 ⇒ 那正式接口合入时「只换适配层」的承诺就无从验证 ⇒ ⇒ 所以生成器
**只通过 `CrmCoreProvider` 取 CRM 字段的值**（`enterprise_payload` /
`contact_payload` / `interaction_payload`）⇒ ⇒ 替身与正式接口对生成器是等价可换的。
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

MOCK_PATH = Path(__file__).resolve().parents[2] / "crm_core_mock.json"

#: 确定性 UUID 的命名空间（固定 ⇒ 跨机器、跨版本一致）
PERF_UUID_NAMESPACE = uuid.UUID("6f2c9d1e-5b74-5c3a-9d8e-1b2c3d4e5f60")


def deterministic_uuid(*parts: Any) -> uuid.UUID:
    """由固定命名空间 + 业务键派生确定性 UUID（uuid5 ⇒ 跨平台一致）。"""
    return uuid.uuid5(PERF_UUID_NAMESPACE, "|".join(str(p) for p in parts))


@runtime_checkable
class CrmCoreProvider(Protocol):
    """CRM 核心对象的字段来源（替身与正式接口共用同一套协议）。"""

    name: str

    def enterprise_payload(self, key: str, ctx: dict[str, Any]) -> dict[str, Any]:
        """返回 CRM 侧的企业字段（键是 CRM 字段名，不是数据库列名）。"""

    def contact_payload(self, key: str, ctx: dict[str, Any]) -> dict[str, Any]:
        """返回 CRM 侧的联系人字段。"""

    def interaction_payload(self, key: str, ctx: dict[str, Any]) -> dict[str, Any]:
        """返回 CRM 侧的互动字段。"""

    def field_map(self, object_name: str) -> dict[str, str]:
        """CRM 字段名 ⇒ 压测表列名。"""

    def required_fields(self, object_name: str) -> tuple[str, ...]:
        """该对象的必填字段（CRM 核心对象的最小字段集）。"""


class CrmCoreMockProvider:
    """本地替身：按 `crm_core_mock.json` 的字段映射与取值文法生成虚构值。"""

    name = "mock"

    def __init__(self, mock_path: str | Path | None = None, *, seed: int = 0) -> None:
        self.path = Path(mock_path) if mock_path else MOCK_PATH
        if not self.path.exists():
            raise FileNotFoundError(f"CRM 替身文件不存在：{self.path}")
        self.data: dict[str, Any] = json.loads(self.path.read_text(encoding="utf-8"))
        self.seed = seed
        self._objects = self.data["objects"]

    # —— 字段映射 ——
    def field_map(self, object_name: str) -> dict[str, str]:
        return dict(self._objects[object_name]["field_map"])

    def required_fields(self, object_name: str) -> tuple[str, ...]:
        return tuple(self._objects[object_name]["required_fields"])

    def optional_fields(self, object_name: str) -> tuple[str, ...]:
        return tuple(self._objects[object_name].get("optional_fields", ()))

    # —— 虚构值 ——
    def enterprise_payload(self, key: str, ctx: dict[str, Any]) -> dict[str, Any]:
        industry = ctx["industry"]
        prefix = ctx["prefix"]
        return {
            "id": str(deterministic_uuid(self.seed, "enterprise", key)),
            "org_id": ctx["org_id"],
            "site_id": ctx["site_id"],
            "name": f"{prefix}{industry}（虚构）{ctx['seq']:05d}",
            "credit_code": f"TESTUSCC-{ctx['seq']:08d}",
            "industry": industry,
            "status": ctx["status"],
            "level": ctx["member_level"],
            "staff_size": ctx["employee_scale"],
        }

    def contact_payload(self, key: str, ctx: dict[str, Any]) -> dict[str, Any]:
        seq = ctx["seq"]
        city = ctx["city"]
        district = ctx["district"]
        street = ctx["street"]
        return {
            "id": str(deterministic_uuid(self.seed, "contact", key)),
            "org_id": ctx["org_id"],
            "site_id": ctx["site_id"],
            "enterprise_id": ctx["enterprise_id"],
            "name": f"虚构人{seq:05d}",
            "email": f"contact{seq:06d}@example.test",
            "mobile": f"+86-000-TEST-{seq:06d}",
            "id_card": f"TESTID-{seq:010d}",
            "status": ctx["status"],
            "title": ctx["title"],
            "address": f"{city}{district}{street} {seq % 999 + 1} 号",
            "is_primary": ctx["is_primary"],
        }

    def interaction_payload(self, key: str, ctx: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": str(deterministic_uuid(self.seed, "interaction", key)),
            "org_id": ctx["org_id"],
            "site_id": ctx["site_id"],
            "enterprise_id": ctx["enterprise_id"],
            "contact_id": ctx.get("contact_id"),
            "channel": ctx["channel"],
            "type": ctx["interaction_type"],
            "status": ctx["status"],
            "happened_at": ctx["happened_at"],
            "amount_cents": ctx.get("amount_cents"),
            "note": f"【虚构】{ctx['channel_label']}沟通纪要 #{ctx['seq']:06d}",
        }


def load_crm_provider(seed: int = 0) -> CrmCoreProvider:
    """按环境变量 `PERF_CRM_PROVIDER` 选择数据源适配层。

    - `mock`（默认）/ `local-json`：用本地替身 `crm_core_mock.json`；
    - 其它值 ⇒ 报错（**不静默回退** ⇒ 免得「以为在用正式接口，其实没有」）。
    """
    import os

    choice = os.getenv("PERF_CRM_PROVIDER", "mock").strip().lower()
    if choice in {"mock", "local-json"}:
        return CrmCoreMockProvider(seed=seed)
    raise ValueError(
        f"PERF_CRM_PROVIDER={choice!r} 未实现：正式 S2-CRM 接口合入后，"
        f"请实现 app.perf.crm_mock.CrmCoreProvider 协议并在此注册"
    )
