"""Delivery documentation for order 22630."""

from __future__ import annotations

from tests.order_22630.conftest import REPO_ROOT


def test_order_22630_doc_has_acceptance_table_and_versions():
    doc = (REPO_ROOT / "docs" / "orders" / "22630.md").read_text(encoding="utf-8")
    assert "| 验收标准 | 测试文件/函数全名 |" in doc or "| 验收标准 |" in doc
    assert "Python" in doc and "3.12.3" in doc and "pytest" in doc
    assert "Rust" in doc and "1.75.0" in doc
    assert "docs/orders/22630.md" in doc or "cryptopatch_rsa_aes_13617" in doc
    assert "/data/clawagent" not in doc and "/tmp/" not in doc


def test_root_readme_indexes_order_22630():
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/orders/22630.md" in readme
    assert "#22630" in readme or "22630" in readme
