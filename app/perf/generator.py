"""确定性数据生成（虚构数据集）。

口径：

- **确定性**：所有随机数来自 `DeterministicRandom`（SplitMix64，纯整数运算 ⇒
  跨 Python 版本一致）⇒ UUID（uuid5）、时间、行序全部可复现 ⇒ ⇒ **同一份
  画像 + 同一个种子 ⇒ 同一份基线**（验收 5.2）；
- **分布接近真实业务**：联系人/互动/报名按 Zipf 长尾、事件按月分布（淡旺季
  权重）、类别与状态按业务占比；
- **只有虚构数据**：人名/邮箱/电话/证件/地址全部走「替身文法」
  （见 `app/perf/pii.py`）⇒ 扫描器零命中；
- **CRM 依赖走替身**：所有 CRM 字段的值由 `CrmCoreProvider` 给出 ⇒ 正式接口
  合入后只换适配层。
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.perf.crm_mock import CrmCoreMockProvider, CrmCoreProvider
from app.perf.pii import PiiHit, PiiScanner
from app.perf.prng import DeterministicRandom, capped_allocation, zipf_weights
from app.perf.profile import Profile
from app.perf.schema import TABLE_SPEC_BY_NAME, TableSpec
from app.perf.writer import BulkWriter

#: 关联/聚合类的分布配置在画像里的键
_DIST_KEYS = {
    "organizations": "organizations",
    "contacts": "contacts",
    "interactions": "interactions",
    "demand_supply_items": "demand_supply_items",
    "knowledge_documents": "knowledge_documents",
    "events": "events",
}


@dataclass
class GenerationResult:
    """一次生成的结果。"""

    counts: dict[str, int] = field(default_factory=dict)
    pii_hits: list[PiiHit] = field(default_factory=list)
    scanned_rows: int = 0
    scanned_values: int = 0
    elapsed_seconds: float = 0.0

    @property
    def pii_hit_count(self) -> int:
        return len(self.pii_hits)


class PerfDataGenerator:
    """按画像生成八张压测表的虚构数据。"""

    def __init__(
        self,
        profile: Profile,
        *,
        crm: CrmCoreProvider | None = None,
        scanner: PiiScanner | None = None,
        batch_size: int = 5000,
    ) -> None:
        self.profile = profile
        self.dist = profile.distribution
        self.crm = crm or CrmCoreMockProvider(seed=profile.seed)
        self.scanner = scanner or PiiScanner()
        self.batch_size = batch_size
        self.rng = DeterministicRandom(profile.seed)
        self.counts = profile.expected_counts
        self.lex = self.dist["lexicon"]
        self._date_start = datetime.strptime(profile.date_start, "%Y-%m-%d").date()
        self._date_end = datetime.strptime(profile.date_end, "%Y-%m-%d").date()
        self.months, self.month_weights = self._build_months()
        self.tenants = self._tenant_org_ids()
        self.sites = self._site_ids()

    # ── 基础工具 ──────────────────────────────────────────────
    def _build_months(self) -> tuple[list[tuple[int, int]], list[float]]:
        months: list[tuple[int, int]] = []
        year, month = self._date_start.year, self._date_start.month
        while (year, month) <= (self._date_end.year, self._date_end.month):
            months.append((year, month))
            month += 1
            if month > 12:
                month, year = 1, year + 1
        weights = [float(w) for w in self.dist["monthly_weights"]]
        if len(weights) != len(months):
            raise ValueError(
                f"画像的 monthly_weights 有 {len(weights)} 项，"
                f"但日期区间跨了 {len(months)} 个月"
            )
        return months, weights

    def _random_timestamp(self, rng: DeterministicRandom) -> datetime:
        """按月度权重抽一个时间点（UTC、整秒）。"""
        idx = rng.weighted_choice(list(enumerate(self.month_weights)))
        year, month = self.months[idx]
        first = date(year, month, 1)
        if month == 12:
            last = date(year, 12, 31)
        else:
            last = date(year, month + 1, 1) - timedelta(days=1)
        lo = max(first, self._date_start)
        hi = min(last, self._date_end)
        day = lo + timedelta(days=rng.randbelow((hi - lo).days + 1))
        return datetime(
            year,
            month,
            day.day,
            rng.randint(8, 21),
            rng.randint(0, 59),
            rng.randint(0, 59),
            tzinfo=timezone.utc,
        )

    def _tenant_org_ids(self) -> list[uuid.UUID]:
        n = int(self.dist["tenant_org_count"])
        return [
            uuid.uuid5(
                uuid.NAMESPACE_URL, f"perf://tenant/{self.profile.seed}/{i}"
            )
            for i in range(n)
        ]

    def _site_ids(self) -> list[uuid.UUID]:
        n = int(self.dist["site_count"])
        return [
            uuid.uuid5(uuid.NAMESPACE_URL, f"perf://site/{self.profile.seed}/{i}")
            for i in range(n)
        ]

    def _weighted(self, rng: DeterministicRandom, mapping: dict[str, Any]) -> str:
        items = [(str(k), float(v)) for k, v in mapping.items()]
        return rng.weighted_choice(items)

    def _scan(self, spec: TableSpec, rows: list[dict[str, Any]], result: GenerationResult) -> None:
        for row in rows:
            result.scanned_rows += 1
            hits = self.scanner.scan_row(spec.name, row)
            if hits:
                result.pii_hits.extend(hits)

    def _flush(
        self,
        writer: BulkWriter,
        spec: TableSpec,
        buffer: list[dict[str, Any]],
        result: GenerationResult,
        counts: dict[str, int],
    ) -> None:
        if not buffer:
            return
        writer.insert(spec, buffer)
        self._scan(spec, buffer, result)
        counts[spec.name] = counts.get(spec.name, 0) + len(buffer)
        buffer.clear()

    # ── 主流程 ────────────────────────────────────────────────
    def generate(self, writer: BulkWriter) -> GenerationResult:
        """生成全部八张表的数据（写入已连接的压测 schema）。"""
        started = time.perf_counter()
        result = GenerationResult()
        counts: dict[str, int] = {}

        enterprises = self._gen_organizations(writer, result, counts)
        contacts_by_enterprise = self._gen_contacts(writer, result, counts, enterprises)
        self._gen_interactions(writer, result, counts, enterprises, contacts_by_enterprise)
        self._gen_demand_supply(writer, result, counts, enterprises)
        documents = self._gen_documents(writer, result, counts, enterprises)
        self._gen_chunks(writer, result, counts, documents)
        events = self._gen_events(writer, result, counts, enterprises)
        self._gen_registrations(writer, result, counts, events, contacts_by_enterprise)

        result.counts = counts
        result.elapsed_seconds = time.perf_counter() - started
        return result

    # ── 1. 会员企业 ───────────────────────────────────────────
    def _gen_organizations(self, writer, result, counts) -> list[dict[str, Any]]:
        spec = TABLE_SPEC_BY_NAME["organizations"]
        n = self.counts["organizations"]
        tenant_ids = self.tenants
        site_ids = self.sites
        site_weights = zipf_weights(len(site_ids), float(self.dist["site_weight_exponent"]))
        tenant_weights = [
            (i, float(w)) for i, w in enumerate(self.dist["tenant_weights"])
        ]
        industries = self.dist["industries"]
        levels = self.dist["member_levels"]
        statuses = self.dist["enterprise_status_weights"]
        scale_cfg = self.dist["employee_scale"]
        prefixes = list(self.lex["company_prefixes"])
        field_map = self.crm.field_map("enterprise")

        buffer: list[dict[str, Any]] = []
        enterprises: list[dict[str, Any]] = []
        for i in range(n):
            rng = self.rng.derive(f"organizations:{i}")
            tenant = tenant_ids[rng.weighted_choice(tenant_weights)]
            site = site_ids[rng.weighted_choice(list(enumerate(site_weights)))]
            industry = self._weighted(rng, industries)
            level = self._weighted(rng, levels)
            status = self._weighted(rng, statuses)
            scale = int(
                scale_cfg["min"]
                + (scale_cfg["max"] - scale_cfg["min"])
                * (rng.random() ** float(scale_cfg["exponent"]))
            )
            created = self._random_timestamp(rng)
            payload = self.crm.enterprise_payload(
                key=str(i),
                ctx={
                    "org_id": str(tenant),
                    "site_id": str(site),
                    "industry": industry,
                    "status": status,
                    "member_level": level,
                    "employee_scale": scale,
                    "seq": i + 1,
                    "prefix": prefixes[i % len(prefixes)],
                },
            )
            row: dict[str, Any] = {col: payload.get(crm) for crm, col in field_map.items()}
            row["id"] = uuid.UUID(payload["id"])
            row["org_id"] = tenant
            row["site_id"] = site
            row["created_at"] = created
            row["created_by"] = "perf-seed"
            row["updated_at"] = created
            row["deleted_at"] = None
            buffer.append(row)
            enterprises.append(
                {
                    "id": row["id"],
                    "org_id": tenant,
                    "site_id": site,
                    "seq": i + 1,
                }
            )
            if len(buffer) >= self.batch_size:
                self._flush(writer, spec, buffer, result, counts)
        self._flush(writer, spec, buffer, result, counts)
        return enterprises

    # ── 2. 联系人 ─────────────────────────────────────────────
    def _gen_contacts(self, writer, result, counts, enterprises) -> list[list[uuid.UUID]]:
        spec = TABLE_SPEC_BY_NAME["contacts"]
        n = self.counts["contacts"]
        cfg = self.dist["contacts"]
        m = len(enterprises)
        weights = [
            float(cfg["base"]) + float(cfg["amplitude"]) / ((i + 1) ** float(cfg["exponent"]))
            for i in range(m)
        ]
        allocation = capped_allocation(
            weights,
            n,
            cap=int(cfg["max_per_enterprise"]),
            minimum=int(cfg["min_per_enterprise"]),
        )
        statuses = cfg["status_weights"]
        titles = list(self.lex["titles"])
        cities = list(self.lex["cities"])
        districts = list(self.lex["districts"])
        streets = list(self.lex["streets"])
        field_map = self.crm.field_map("contact")

        by_enterprise: list[list[uuid.UUID]] = []
        buffer: list[dict[str, Any]] = []
        seq = 0
        for idx, ent in enumerate(enterprises):
            contacts: list[uuid.UUID] = []
            for k in range(allocation[idx]):
                seq += 1
                rng = self.rng.derive(f"contacts:{idx}:{k}")
                created = self._random_timestamp(rng)
                payload = self.crm.contact_payload(
                    key=f"{idx}:{k}",
                    ctx={
                        "seq": seq,
                        "org_id": str(ent["org_id"]),
                        "site_id": str(ent["site_id"]),
                        "enterprise_id": str(ent["id"]),
                        "status": self._weighted(rng, statuses),
                        "title": titles[rng.randbelow(len(titles))],
                        "city": cities[rng.randbelow(len(cities))],
                        "district": districts[rng.randbelow(len(districts))],
                        "street": streets[rng.randbelow(len(streets))],
                        "is_primary": k == 0 and rng.random() < float(cfg["primary_ratio"]),
                    },
                )
                row = {col: payload.get(crm) for crm, col in field_map.items()}
                row["id"] = uuid.UUID(payload["id"])
                row["org_id"] = ent["org_id"]
                row["site_id"] = ent["site_id"]
                row["enterprise_id"] = ent["id"]
                row["email"] = payload["email"]
                row["mobile"] = payload["mobile"]
                row["id_card"] = payload["id_card"]
                row["name"] = payload["name"]
                row["created_at"] = created
                row["created_by"] = "perf-seed"
                row["updated_at"] = created
                row["deleted_at"] = None
                buffer.append(row)
                contacts.append(row["id"])
                if len(buffer) >= self.batch_size:
                    self._flush(writer, spec, buffer, result, counts)
            by_enterprise.append(contacts)
        self._flush(writer, spec, buffer, result, counts)
        return by_enterprise

    # ── 3. 互动记录 ───────────────────────────────────────────
    def _gen_interactions(self, writer, result, counts, enterprises, contacts_by_enterprise) -> None:
        spec = TABLE_SPEC_BY_NAME["interactions"]
        n = self.counts["interactions"]
        cfg = self.dist["interactions"]
        m = len(enterprises)
        weights = zipf_weights(m, float(cfg["exponent"]))
        allocation = capped_allocation(
            weights, n, cap=int(cfg["max_per_enterprise"]), minimum=0
        )
        channels = cfg["channels"]
        types = cfg["types"]
        statuses = cfg["statuses"]
        field_map = self.crm.field_map("interaction")
        channel_labels = {
            "visit": "到访",
            "call": "电话",
            "meeting": "会议",
            "email": "邮件",
            "online": "线上",
        }

        buffer: list[dict[str, Any]] = []
        seq = 0
        for idx, ent in enumerate(enterprises):
            contacts = contacts_by_enterprise[idx]
            for k in range(allocation[idx]):
                seq += 1
                rng = self.rng.derive(f"interactions:{idx}:{k}")
                channel = self._weighted(rng, channels)
                interaction_type = self._weighted(rng, types)
                status = self._weighted(rng, statuses)
                happened_at = self._random_timestamp(rng)
                contact_id = None
                if contacts and rng.random() < float(cfg["contact_link_ratio"]):
                    contact_id = contacts[rng.randbelow(len(contacts))]
                amount_cents = None
                if rng.random() < float(cfg["amount_ratio"]):
                    lo = int(cfg["amount_min_cents"])
                    hi = int(cfg["amount_max_cents"])
                    amount_cents = rng.randint(lo, hi)
                payload = self.crm.interaction_payload(
                    key=f"{idx}:{k}",
                    ctx={
                        "seq": seq,
                        "org_id": str(ent["org_id"]),
                        "site_id": str(ent["site_id"]),
                        "enterprise_id": str(ent["id"]),
                        "contact_id": str(contact_id) if contact_id else None,
                        "channel": channel,
                        "channel_label": channel_labels.get(channel, channel),
                        "interaction_type": interaction_type,
                        "status": status,
                        "happened_at": happened_at.isoformat(),
                        "amount_cents": amount_cents,
                    },
                )
                row = {col: payload.get(crm) for crm, col in field_map.items()}
                row["id"] = uuid.UUID(payload["id"])
                row["org_id"] = ent["org_id"]
                row["site_id"] = ent["site_id"]
                row["enterprise_id"] = ent["id"]
                row["contact_id"] = contact_id
                row["channel"] = channel
                row["interaction_type"] = interaction_type
                row["status"] = status
                row["happened_at"] = happened_at
                row["amount_cents"] = amount_cents
                row["note"] = payload["note"]
                row["created_at"] = happened_at
                row["created_by"] = "perf-seed"
                row["updated_at"] = happened_at
                row["deleted_at"] = None
                buffer.append(row)
                if len(buffer) >= self.batch_size:
                    self._flush(writer, spec, buffer, result, counts)
        self._flush(writer, spec, buffer, result, counts)

    # ── 4. 供需条目 ───────────────────────────────────────────
    def _gen_demand_supply(self, writer, result, counts, enterprises) -> None:
        spec = TABLE_SPEC_BY_NAME["demand_supply_items"]
        n = self.counts["demand_supply_items"]
        cfg = self.dist["demand_supply_items"]
        m = len(enterprises)
        weights = zipf_weights(m, float(cfg["exponent"]))
        allocation = capped_allocation(weights, n, cap=int(cfg["max_per_enterprise"]), minimum=0)
        item_types = cfg["item_types"]
        categories = cfg["categories"]
        statuses = cfg["statuses"]
        units = list(self.lex["units"])

        buffer: list[dict[str, Any]] = []
        seq = 0
        for idx, ent in enumerate(enterprises):
            for k in range(allocation[idx]):
                seq += 1
                rng = self.rng.derive(f"items:{idx}:{k}")
                item_type = self._weighted(rng, item_types)
                category = self._weighted(rng, categories)
                status = self._weighted(rng, statuses)
                quantity = rng.randint(1, 500)
                unit = units[rng.randbelow(len(units))]
                price = None
                if rng.random() < float(cfg["price_ratio"]):
                    price = rng.randint(1000, 20_000_000)
                published_at = self._random_timestamp(rng)
                row = {
                    "id": uuid.uuid5(
                        uuid.NAMESPACE_URL,
                        f"perf://item/{self.profile.seed}/{idx}/{k}",
                    ),
                    "org_id": ent["org_id"],
                    "site_id": ent["site_id"],
                    "enterprise_id": ent["id"],
                    "item_type": item_type,
                    "category": category,
                    "title": f"【虚构】{category}供需：{quantity}{unit}",
                    "quantity": quantity,
                    "unit_price_cents": price,
                    "currency": "CNY",
                    "status": status,
                    "published_at": published_at,
                    "created_at": published_at,
                    "created_by": "perf-seed",
                    "updated_at": published_at,
                    "deleted_at": None,
                }
                buffer.append(row)
                if len(buffer) >= self.batch_size:
                    self._flush(writer, spec, buffer, result, counts)
        self._flush(writer, spec, buffer, result, counts)

    # ── 5. 知识库文档 ─────────────────────────────────────────
    def _gen_documents(self, writer, result, counts, enterprises) -> list[dict[str, Any]]:
        spec = TABLE_SPEC_BY_NAME["knowledge_documents"]
        n = self.counts["knowledge_documents"]
        cfg = self.dist["knowledge_documents"]
        types = cfg["types"]
        categories = cfg["categories"]
        statuses = cfg["statuses"]
        topics = list(self.lex["doc_topics"])
        m = len(enterprises)
        ent_weights = zipf_weights(m, 0.8)

        buffer: list[dict[str, Any]] = []
        documents: list[dict[str, Any]] = []
        for i in range(n):
            rng = self.rng.derive(f"documents:{i}")
            platform = rng.random() < float(cfg["platform_ratio"])
            doc_type = self._weighted(rng, types)
            category = self._weighted(rng, categories)
            status = self._weighted(rng, statuses)
            topic = topics[rng.randbelow(len(topics))]
            published_at = self._random_timestamp(rng)
            if platform:
                tenant = self.tenants[0]
                site = self.sites[0]
                enterprise_id = None
            else:
                ent = enterprises[rng.weighted_choice(list(enumerate(ent_weights)))]
                tenant = ent["org_id"]
                site = ent["site_id"]
                enterprise_id = ent["id"]
            row = {
                "id": uuid.uuid5(
                    uuid.NAMESPACE_URL, f"perf://document/{self.profile.seed}/{i}"
                ),
                "org_id": tenant,
                "site_id": site,
                "enterprise_id": enterprise_id,
                "title": f"【虚构】{doc_type}：{topic}",
                "category": category,
                "doc_type": doc_type,
                "version": rng.randint(1, int(cfg["version_max"])),
                "word_count": rng.randint(300, 20000),
                "status": status,
                "published_at": published_at,
                "created_at": published_at,
                "created_by": "perf-seed",
                "updated_at": published_at,
                "deleted_at": None,
            }
            buffer.append(row)
            documents.append(
                {
                    "id": row["id"],
                    "org_id": tenant,
                    "site_id": site,
                    "created_at": published_at,
                }
            )
            if len(buffer) >= self.batch_size:
                self._flush(writer, spec, buffer, result, counts)
        self._flush(writer, spec, buffer, result, counts)
        return documents

    # ── 6. 文档切片 ───────────────────────────────────────────
    def _gen_chunks(self, writer, result, counts, documents) -> None:
        spec = TABLE_SPEC_BY_NAME["document_chunks"]
        per_doc = self.profile.chunk_per_doc
        topics = list(self.lex["doc_topics"])
        buffer: list[dict[str, Any]] = []
        for d_idx, doc in enumerate(documents):
            for c in range(per_doc):
                rng = self.rng.derive(f"chunks:{d_idx}:{c}")
                topic = topics[rng.randbelow(len(topics))]
                content = (
                    f"【虚构】{topic} · 第 {c + 1} 段 · 关键词 {rng.randint(1, 999):03d} · "
                    f"本段为压测占位文本，不含任何真实信息"
                )
                row = {
                    "id": uuid.uuid5(
                        uuid.NAMESPACE_URL,
                        f"perf://chunk/{self.profile.seed}/{d_idx}/{c}",
                    ),
                    "org_id": doc["org_id"],
                    "site_id": doc["site_id"],
                    "document_id": doc["id"],
                    "chunk_index": c,
                    "content": content,
                    "token_count": rng.randint(80, 600),
                    "embedding": None,
                    "created_at": doc["created_at"],
                    "created_by": "perf-seed",
                    "updated_at": doc["created_at"],
                    "deleted_at": None,
                }
                buffer.append(row)
                if len(buffer) >= self.batch_size:
                    self._flush(writer, spec, buffer, result, counts)
        self._flush(writer, spec, buffer, result, counts)

    # ── 7. 活动 ───────────────────────────────────────────────
    def _gen_events(self, writer, result, counts, enterprises) -> list[dict[str, Any]]:
        spec = TABLE_SPEC_BY_NAME["events"]
        n = self.counts["events"]
        cfg = self.dist["events"]
        types = cfg["types"]
        statuses = cfg["statuses"]
        topics = list(self.lex["event_topics"])
        cities = list(self.lex["cities"])
        districts = list(self.lex["districts"])
        streets = list(self.lex["streets"])
        m = len(enterprises)
        ent_weights = zipf_weights(m, 0.8)

        # 报名分配先算出来 ⇒ 活动行里的 registration_count 是**真值**（不是占位）
        reg_cfg = cfg["registration"]
        reg_allocation = capped_allocation(
            zipf_weights(n, float(reg_cfg["exponent"])),
            self.counts["event_registrations"],
            cap=int(reg_cfg["max_per_event"]),
            minimum=0,
        )

        buffer: list[dict[str, Any]] = []
        events: list[dict[str, Any]] = []
        for i in range(n):
            rng = self.rng.derive(f"events:{i}")
            platform = rng.random() < float(cfg["platform_ratio"])
            event_type = self._weighted(rng, types)
            status = self._weighted(rng, statuses)
            topic = topics[rng.randbelow(len(topics))]
            starts_at = self._random_timestamp(rng)
            ends_at = starts_at + timedelta(hours=rng.randint(2, 10))
            if platform:
                tenant = self.tenants[0]
                site = self.sites[0]
                enterprise_id = None
            else:
                ent = enterprises[rng.weighted_choice(list(enumerate(ent_weights)))]
                tenant = ent["org_id"]
                site = ent["site_id"]
                enterprise_id = ent["id"]
            row = {
                "id": uuid.uuid5(
                    uuid.NAMESPACE_URL, f"perf://event/{self.profile.seed}/{i}"
                ),
                "org_id": tenant,
                "site_id": site,
                "enterprise_id": enterprise_id,
                "name": f"【虚构】{event_type}：{topic}",
                "event_type": event_type,
                "venue": (
                    f"{cities[rng.randbelow(len(cities))]}"
                    f"{districts[rng.randbelow(len(districts))]}"
                    f"{streets[rng.randbelow(len(streets))]} {rng.randint(1, 999)} 号"
                ),
                "capacity": rng.randint(int(cfg["capacity_min"]), int(cfg["capacity_max"])),
                "registration_count": reg_allocation[i],
                "status": status,
                "starts_at": starts_at,
                "ends_at": ends_at,
                "created_at": starts_at - timedelta(days=rng.randint(3, 60)),
                "created_by": "perf-seed",
                "updated_at": starts_at,
                "deleted_at": None,
            }
            buffer.append(row)
            events.append(
                {
                    "id": row["id"],
                    "org_id": tenant,
                    "site_id": site,
                    "starts_at": starts_at,
                    "registration_count": reg_allocation[i],
                }
            )
            if len(buffer) >= self.batch_size:
                self._flush(writer, spec, buffer, result, counts)
        self._flush(writer, spec, buffer, result, counts)
        return events

    # ── 8. 活动报名 ───────────────────────────────────────────
    def _gen_registrations(self, writer, result, counts, events, contacts_by_enterprise) -> None:
        spec = TABLE_SPEC_BY_NAME["event_registrations"]
        n = self.counts["event_registrations"]
        cfg = self.dist["events"]["registration"]
        allocation = [int(ev["registration_count"]) for ev in events]
        if sum(allocation) != n:
            raise ValueError(
                f"报名分配合计 {sum(allocation)} ≠ 目标 {n}"
            )
        statuses = cfg["statuses"]
        sources = cfg["sources"]
        flat_contacts = [cid for group in contacts_by_enterprise for cid in group]

        buffer: list[dict[str, Any]] = []
        seq = 0
        for idx, ev in enumerate(events):
            for k in range(allocation[idx]):
                seq += 1
                rng = self.rng.derive(f"registrations:{idx}:{k}")
                contact_id = flat_contacts[rng.randbelow(len(flat_contacts))]
                registered_at = ev["starts_at"] - timedelta(
                    days=rng.randint(0, 45), minutes=rng.randint(0, 1439)
                )
                checkin_at = None
                if rng.random() < float(cfg["checkin_ratio"]):
                    checkin_at = ev["starts_at"] + timedelta(minutes=rng.randint(0, 240))
                row = {
                    "id": uuid.uuid5(
                        uuid.NAMESPACE_URL,
                        f"perf://registration/{self.profile.seed}/{idx}/{k}",
                    ),
                    "org_id": ev["org_id"],
                    "site_id": ev["site_id"],
                    "event_id": ev["id"],
                    "contact_id": contact_id,
                    "registration_status": self._weighted(rng, statuses),
                    "registered_at": registered_at,
                    "checkin_at": checkin_at,
                    "source": self._weighted(rng, sources),
                    "created_at": registered_at,
                    "created_by": "perf-seed",
                    "updated_at": registered_at,
                    "deleted_at": None,
                }
                buffer.append(row)
                if len(buffer) >= self.batch_size:
                    self._flush(writer, spec, buffer, result, counts)
        self._flush(writer, spec, buffer, result, counts)
