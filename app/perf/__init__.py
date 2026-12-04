"""压测环境与虚构数据集（S4-PERF-001 · 订单 2961）。

本包只放**压测专用**的东西：

- `schema.py`：8 张压测业务表的**规格说明**（列/索引/外键/约束）；
- `profile.py`：数据分布画像（YAML）的加载与哈希；
- `prng.py`：与 Python 版本无关的**确定性随机数**（基线哈希可复现的前提）；
- `crm_mock.py`：S2-CRM 未合入时的**本地替身**（字段映射 + 切换点）；
- `pii.py`：个人信息扫描器（全量扫，不抽样）；
- `generator.py`：确定性数据生成；
- `stats.py`：`COUNT(*)` 统计 + 规范化哈希。

⚠️ **为什么单独一个包**：压测表**不属于应用业务表** ⇒ 不能进
`app/core/db.py` 的 `Base.metadata`（那是应用模型 ⇒ 会被
`create_all` 在任何环境建出来 ⇒ 会污染应用库）⇒ ⇒ 压测表由**自己的
Alembic 链**（`migrations/perf/`）建在**自己的 schema**（`perf`）里。
"""

from __future__ import annotations

__all__ = ["PERF_SCHEMA_NAME"]

PERF_SCHEMA_NAME = "perf"
