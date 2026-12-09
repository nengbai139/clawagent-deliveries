"""验收标准 2：脱敏工具 ≥200 合成样本；手机号 / 身份证召回 100%，姓名 / 地址 ≥95%。"""

from __future__ import annotations

import csv
from pathlib import Path

from app.security.anonymizer import redact, restore

ROOT = Path(__file__).resolve().parents[2]


def test_samples_csv_has_at_least_200_rows():
    csv_path = ROOT / "samples" / "redact_samples.csv"
    with open(csv_path, "r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) >= 200, f"样本只有 {len(rows)} 条"
    labels = {r["label"] for r in rows}
    assert "phone" in labels and "id_card" in labels and "name" in labels and "address" in labels


def _eval_metrics():
    csv_path = ROOT / "samples" / "redact_samples.csv"
    with open(csv_path, "r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    type_map = {"电话": "phone", "身份证": "id_card", "银行卡": "bank_card", "姓名": "name", "地址": "address"}
    from collections import Counter

    label_count, hit_count = Counter(), Counter()
    for r in rows:
        expected = set(r["label"].split(",")) if r["label"] != "none" else set()
        _, mapping = redact(r["text"])
        detected = set()
        for p in mapping:
            kind = p.strip("〔〕").split("_")[0]
            if kind in type_map:
                detected.add(type_map[kind])
        for t in expected:
            label_count[t] += 1
            if t in detected:
                hit_count[t] += 1
    return label_count, hit_count


def test_phone_and_id_recall_100_percent():
    label_count, hit_count = _eval_metrics()
    assert hit_count["phone"] == label_count["phone"]
    assert hit_count["id_card"] == label_count["id_card"]


def test_name_and_address_recall_at_least_95_percent():
    label_count, hit_count = _eval_metrics()
    assert hit_count["name"] / label_count["name"] >= 0.95
    assert hit_count["address"] / label_count["address"] >= 0.95


def test_boundary_phone_with_space_and_hyphen():
    text, mapping = redact("电话 138-0013-8000 或 138 0013 8000")
    assert "138-0013-8000" in mapping.values()
    assert "138 0013 8000" in mapping.values()
    assert "13800138000" not in text


def test_foreign_name_redacted():
    text, mapping = redact("我叫 John Smith，来自海外")
    assert "John Smith" in mapping.values()


def test_redact_restore_roundtrip():
    original = "我叫王小明，电话13800138000，住址：北京市朝阳区望京街道阜通东大街6号院3号楼2单元502室"
    redacted, mapping = redact(original)
    assert "13800138000" not in redacted
    assert "王小明" not in redacted
    assert restore(redacted, mapping) == original
