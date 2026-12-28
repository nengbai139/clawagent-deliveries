#!/usr/bin/env python3
"""Static scan proving application secrets/PII are not hardcoded in main sources."""
from __future__ import annotations

import re
import sys
from pathlib import Path

B4_DIR = Path(__file__).resolve().parents[1]
SCAN_ROOTS = [
    B4_DIR / "workspace" / "src" / "main" / "java",
    B4_DIR / "reference_solution" / "src" / "main" / "java",
]
YAML_FILE = B4_DIR / "workspace" / "src" / "main" / "resources" / "application.yml"

SUSPICIOUS = [
    ("phone_literal", re.compile(r"\b1[3-9]\d{9}\b")),
    ("hardcoded_secret_assignment", re.compile(
        r"\b(?:secret|password|passwd|token|api_?key|enc_?key)\b\s*=\s*\"[A-Za-z0-9+/=_-]{6,}\"",
        re.IGNORECASE)),
    ("base64_32byte_key", re.compile(r"\"[A-Za-z0-9+/]{43}=\"")),
]

files = sorted(p for root in SCAN_ROOTS for p in root.rglob("*.java"))
violations: list[str] = []

for path in files:
    rel = path.relative_to(B4_DIR)
    text = path.read_text(encoding="utf-8")
    for name, pattern in SUSPICIOUS:
        for match in pattern.finditer(text):
            line_no = text.count("\n", 0, match.start()) + 1
            violations.append(f"{rel}:{line_no}:{name}:{match.group(0)}")

if YAML_FILE.exists():
    rel_yaml = YAML_FILE.relative_to(B4_DIR)
    for line_no, line in enumerate(YAML_FILE.read_text(encoding="utf-8").splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        key, value = stripped.split(":", 1)
        key_l = key.strip().lower()
        if any(word in key_l for word in ("secret", "key", "password")) and "${" not in value:
            violations.append(f"{rel_yaml}:{line_no}:literal_config_value:{stripped}")

print(f"HARDCODE_SCAN_FILES={len(files) + (1 if YAML_FILE.exists() else 0)}")
for violation in violations:
    print(f"VIOLATION {violation}")
print(f"HARDCODE_SCAN_VIOLATIONS={len(violations)}")
if violations:
    sys.exit(1)
print("HARDCODE_SCAN_OK")
