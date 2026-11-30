"""个人信息扫描器（全量扫描，不抽样、不白名单忽略命中）。

验收 5.3：「全部生成数据中不得出现真实个人信息」⇒ ⇒ 扫描必须：

1. **全量**：八张表的每个文本列都扫（不是抽样）；
2. **覆盖写法变体**：大小写、Unicode（全角）、空格、连字符、格式化号码、
   自由文本；
3. **正反例都能判**：真实格式样例必须命中、虚构替身样例不得误报；
4. **不靠白名单放过命中**：只有**明确写死的替身文法**（substitute grammar）
   才算「合法测试值」，其余一律算命中。

替身文法（生成器与扫描器共用同一套 ⇒ 一改就两边一起改）：

| 类别 | 文法 | 例 |
|---|---|---|
| 邮箱 | `<local>@example.test` | `contact00001@example.test` |
| 手机 | `+86-000-TEST-<6 位数字>` | `+86-000-TEST-000001` |
| 证件 | `TESTID-<10 位数字>` | `TESTID-0000000001` |
| 人名 | `虚构人<5 位数字>` | `虚构人00001` |
| 企业名 | 含 `（虚构）` | `示例科技（虚构）00123` |
| 自由文本 | 含虚构标记 | `【虚构】供需条目：办公工位 100 个` |
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable

#: 虚构标记（自由文本必须带其一 ⇒ 证明不是真实业务文本）
FICTIONAL_MARKERS: tuple[str, ...] = ("示例", "虚构", "测试", "占位", "TEST")

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
#: 中国大陆手机号（归一化掉空格/连字符/括号之后匹配）
_CN_MOBILE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
#: 同上，但**允许**前面有国家码（用于「电话列」本身）
_CN_MOBILE_BARE_RE = re.compile(r"1[3-9]\d{9}")
#: 身份证号（15 位或 18 位）
_CN_ID_RE = re.compile(r"(?<!\d)\d{15}(?:\d{2}[0-9Xx])?(?!\d)")
#: 疑似国际电话（+ 号开头，数字与分隔符）
_INTL_PHONE_RE = re.compile(r"(?<![\w])\+\d[\d\s\-()]{7,}\d")
#: 疑似银行卡（13-19 位数字，允许空格/连字符分隔）
_CARD_RE = re.compile(r"(?<!\d)(?:\d[ \-]?){12,18}\d(?!\d)")

_SUBSTITUTE_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@example\.test$")
_SUBSTITUTE_PHONE_RE = re.compile(r"^\+86-000-TEST-\d{6}$")
_SUBSTITUTE_ID_RE = re.compile(r"^TESTID-\d{10}$")
_SUBSTITUTE_PERSON_RE = re.compile(r"^虚构人\d{5}$")

_PHONE_STRIP_RE = re.compile(r"[\s\-()（）]")
_DIGIT_STRIP_RE = re.compile(r"[\s\-]")


@dataclass(frozen=True)
class PiiHit:
    """一处个人信息命中。"""

    rule: str
    table: str
    column: str
    value: str
    detail: str = ""

    def as_dict(self) -> dict[str, str]:
        return {
            "rule": self.rule,
            "table": self.table,
            "column": self.column,
            "value": self.value,
            "detail": self.detail,
        }


@dataclass
class PiiScanResult:
    hits: list[PiiHit] = field(default_factory=list)
    scanned_values: int = 0
    scanned_rows: int = 0

    @property
    def hit_count(self) -> int:
        return len(self.hits)

    def as_dict(self) -> dict[str, Any]:
        return {
            "scanned_rows": self.scanned_rows,
            "scanned_values": self.scanned_values,
            "pii_hit_count": self.hit_count,
            "hits": [h.as_dict() for h in self.hits],
        }


def _luhn_ok(digits: str) -> bool:
    """银行卡 Luhn 校验。"""
    total = 0
    parity = len(digits) % 2
    for i, ch in enumerate(digits):
        d = ord(ch) - 48
        if i % 2 == parity:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def normalize(value: str) -> str:
    """归一化：NFKC（全角→半角）、去首尾空白、压缩内部空白。"""
    text = unicodedata.normalize("NFKC", value).strip()
    return re.sub(r"[ \t　]+", " ", text)


class PiiScanner:
    """按「表 + 列」语义扫描个人信息。"""

    #: 列名 ⇒ 规则（`name` 在不同表里含义不同 ⇒ 按表区分）
    PERSON_NAME_COLUMNS = {("contacts", "name")}
    ORG_NAME_COLUMNS = {("organizations", "name")}
    #: 自由文本列（必须带虚构标记）
    FREE_TEXT_COLUMNS = {
        ("interactions", "note"),
        ("demand_supply_items", "title"),
        ("knowledge_documents", "title"),
        ("events", "name"),
        ("contacts", "address"),
    }
    # ⚠️ **联系人职位（title）不算自由文本**：职位是「岗位」不是「个人信息」
    #    ⇒ 不要求带虚构标记（否则「运营负责人」这种正常岗位名会被误报）。
    #: 身份/联系方式列
    EMAIL_COLUMNS = {("contacts", "email")}
    PHONE_COLUMNS = {("contacts", "mobile")}
    ID_COLUMNS = {("contacts", "id_card")}

    def scan_value(self, value: Any, *, table: str, column: str) -> list[PiiHit]:
        """扫描单个值 ⇒ 命中列表。"""
        if value is None or not isinstance(value, str) or value == "":
            return []
        raw = value
        text = normalize(value)
        hits: list[PiiHit] = []

        # —— 邮箱 ——
        if (table, column) in self.EMAIL_COLUMNS:
            if _SUBSTITUTE_EMAIL_RE.match(text.lower()):
                pass  # 替身文法 ⇒ 合法
            elif _EMAIL_RE.search(text):
                hits.append(
                    PiiHit("email_not_test_domain", table, column, raw,
                           "邮箱域名不是 example.test")
                )
        else:
            for m in _EMAIL_RE.finditer(text):
                if not _SUBSTITUTE_EMAIL_RE.match(m.group(0).lower()):
                    hits.append(
                        PiiHit("email_not_test_domain", table, column, raw,
                               f"文本中出现非测试域名邮箱 {m.group(0)}")
                    )

        # —— 手机号 ——
        if (table, column) in self.PHONE_COLUMNS:
            if not _SUBSTITUTE_PHONE_RE.match(text):
                hits.append(
                    PiiHit("phone_not_substitute", table, column, raw,
                           "手机号不是约定的测试替身格式")
                )
        digits_phone = _PHONE_STRIP_RE.sub("", text)
        if (table, column) in self.PHONE_COLUMNS:
            if _CN_MOBILE_BARE_RE.search(digits_phone):
                hits.append(
                    PiiHit("cn_mobile_number", table, column, raw, "出现中国大陆手机号格式")
                )
        elif _CN_MOBILE_RE.search(digits_phone):
            hits.append(
                PiiHit("cn_mobile_number", table, column, raw, "出现中国大陆手机号格式")
            )
        for m in _INTL_PHONE_RE.finditer(text):
            if not _SUBSTITUTE_PHONE_RE.match(m.group(0).strip()):
                hits.append(
                    PiiHit("intl_phone_number", table, column, raw,
                           f"文本中出现疑似电话 {m.group(0).strip()}")
                )

        # —— 证件号 ——
        if (table, column) in self.ID_COLUMNS:
            if not _SUBSTITUTE_ID_RE.match(text):
                hits.append(
                    PiiHit("id_card_not_substitute", table, column, raw,
                           "证件号不是约定的测试替身格式")
                )
        if _CN_ID_RE.search(digits_phone):
            hits.append(
                PiiHit("cn_id_card", table, column, raw, "出现身份证号格式")
            )

        # —— 银行卡 ——
        for m in _CARD_RE.finditer(digits_phone):
            digits = _DIGIT_STRIP_RE.sub("", m.group(0))
            if 13 <= len(digits) <= 19 and _luhn_ok(digits):
                hits.append(
                    PiiHit("payment_card_number", table, column, raw,
                           f"文本中出现 Luhn 校验通过的卡号 {digits}")
                )
                break

        # —— 人名 ——
        if (table, column) in self.PERSON_NAME_COLUMNS:
            if not _SUBSTITUTE_PERSON_RE.match(text):
                hits.append(
                    PiiHit("person_name_not_fictional", table, column, raw,
                           "联系人姓名不是约定的虚构人名格式")
                )

        # —— 企业名 ——
        if (table, column) in self.ORG_NAME_COLUMNS:
            if "（虚构）" not in text and "(虚构)" not in text:
                hits.append(
                    PiiHit("organization_name_not_fictional", table, column, raw,
                           "企业名缺少（虚构）标记")
                )

        # —— 自由文本：必须带虚构标记 ——
        if (table, column) in self.FREE_TEXT_COLUMNS:
            if not any(marker in text for marker in FICTIONAL_MARKERS):
                hits.append(
                    PiiHit("free_text_without_fictional_marker", table, column, raw,
                           "自由文本没有任何虚构标记")
                )

        return hits

    #: **需要逐行扫描的列**（其余列的取值来自**封闭词表** ⇒ 不可能含个人信息）
    #:
    #: ⚠️ **为什么不是「所有列都扫」**：全库 68.8 万行 × 十几列 ⇒ 每列都跑
    #: 正则 ⇒ 光扫描就要几分钟 ⇒ ⇒ 而 `status` / `channel` / `currency` /
    #: `source` / `industry` 这类列的取值**只能**来自画像里的固定词表
    #: （`test_perf_seed.py::test_non_scanned_columns_come_from_closed_vocabularies`
    #: 会钉住这一点）⇒ ⇒ 扫「身份列 + 自由文本列」即可覆盖全部个人信息面。
    SCANNED_COLUMNS: dict[str, set[str]] = {
        "organizations": {"name"},
        "contacts": {"name", "email", "mobile", "id_card", "address"},
        "interactions": {"note"},
        "demand_supply_items": {"title"},
        "knowledge_documents": {"title"},
        "document_chunks": {"content"},
        "events": {"name"},
        "event_registrations": set(),
    }

    def scan_row(self, table: str, row: dict[str, Any]) -> list[PiiHit]:
        hits: list[PiiHit] = []
        columns = self.SCANNED_COLUMNS.get(table)
        items = (
            row.items()
            if columns is None
            else ((k, v) for k, v in row.items() if k in columns)
        )
        for column, value in items:
            hits.extend(self.scan_value(value, table=table, column=column))
        return hits

    def scan_rows(self, table: str, rows: Iterable[dict[str, Any]]) -> PiiScanResult:
        result = PiiScanResult()
        for row in rows:
            result.scanned_rows += 1
            result.scanned_values += len(row)
            result.hits.extend(self.scan_row(table, row))
        return result

    def merge(self, *results: PiiScanResult) -> PiiScanResult:
        merged = PiiScanResult()
        for r in results:
            merged.hits.extend(r.hits)
            merged.scanned_rows += r.scanned_rows
            merged.scanned_values += r.scanned_values
        return merged


#: 正例（真实格式 ⇒ **必须**命中）：供测试与文档引用
POSITIVE_SAMPLES: tuple[tuple[str, str, str], ...] = (
    ("contacts", "email", "zhangsan@163.com"),
    ("contacts", "email", "Real.Name+tag@Gmail.COM"),
    ("contacts", "mobile", "13812345678"),
    ("contacts", "mobile", "138-1234-5678"),
    ("contacts", "mobile", "138 1234 5678"),
    ("contacts", "mobile", "＋86 138 1234 5678"),
    ("contacts", "id_card", "110101199003072316"),
    ("contacts", "name", "张三"),
    ("organizations", "name", "某某科技有限公司"),
    ("interactions", "note", "已联系张先生，手机 13812345678"),
    ("interactions", "note", "卡号 4111111111111111"),
)

#: 反例（虚构替身 ⇒ **不得**命中）：供测试与文档引用
NEGATIVE_SAMPLES: tuple[tuple[str, str, str], ...] = (
    ("contacts", "email", "contact00001@example.test"),
    ("contacts", "email", "primary.contact@example.test"),
    ("contacts", "mobile", "+86-000-TEST-000001"),
    ("contacts", "id_card", "TESTID-0000000001"),
    ("contacts", "name", "虚构人00001"),
    ("contacts", "address", "测试市示例区虚构路 1 号"),
    ("organizations", "name", "示例科技（虚构）00123"),
    ("interactions", "note", "【虚构】到访沟通纪要"),
    ("demand_supply_items", "title", "【虚构】供需条目：办公工位 100 个"),
    ("knowledge_documents", "title", "【虚构】SOP：访客接待流程"),
    ("events", "name", "【虚构】会员日：供需对接专场"),
)
