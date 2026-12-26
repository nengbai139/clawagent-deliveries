#!/usr/bin/env python3
"""Apply a deliberate defect to a copy of the reference solution.

Usage: mutate.py <mutant-name> <dir>
  no_stock_check   <dir> is a backend project dir
  no_four_eyes     <dir> is a backend project dir
  ignore_status_filter <dir> is a backend project dir
  hardcoded_summary <dir> is a frontend project dir
"""
import sys
from pathlib import Path

name = sys.argv[1]
target = Path(sys.argv[2])

if name in ("no_stock_check", "no_four_eyes", "ignore_status_filter"):
    path = target / "src/main/java/com/example/transfer/service/TransferOrderService.java"
    text = path.read_text(encoding="utf-8")
    if name == "no_stock_check":
        old = "if (available < item.getQuantity()) {"
        assert old in text, "pattern not found"
        text = text.replace(old, "if (false && available < item.getQuantity()) {", 1)
    elif name == "no_four_eyes":
        old = "if (approvedBy.equals(order.getCreatedBy())) {"
        assert text.count(old) == 2, f"expected 2 occurrences, got {text.count(old)}"
        text = text.replace(old, "if (false && approvedBy.equals(order.getCreatedBy())) {")
    elif name == "ignore_status_filter":
        old = """            if (status != null) {
                predicates.add(cb.equal(root.get("status"), status));
            }"""
        assert old in text, "pattern not found"
        text = text.replace(old, "            // mutant: status filter intentionally ignored")
    path.write_text(text, encoding="utf-8")
elif name == "hardcoded_summary":
    path = target / "src/App.vue"
    text = path.read_text(encoding="utf-8")
    old = "{{ dashboard ? dashboard.totalOrders : '-' }}"
    assert old in text, "pattern not found"
    text = text.replace(old, "5", 1)
    path.write_text(text, encoding="utf-8")
else:
    raise SystemExit(f"unknown mutant: {name}")
print(f"applied mutant {name} to {target}")
