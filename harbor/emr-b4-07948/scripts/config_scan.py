"""AST 扫描：证明连接串/端口/锁会话名等配置只在 scripts/config.py 定义默认值。"""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import config

FORBIDDEN_SUBSTRINGS = ("postgresql://", "postgres://")
FORBIDDEN_EXACT_STRINGS = {config.LOCK_APP_NAME}
FORBIDDEN_INTS = {config.PG_PORT}
SCAN_EXCLUDE = {"config.py", "config_scan.py"}


def scan() -> dict[str, object]:
    scripts_dir = config.HARBOR_ROOT / "scripts"
    violations: list[dict[str, object]] = []
    scanned: list[str] = []
    for path in sorted(scripts_dir.glob("*.py")):
        if path.name in SCAN_EXCLUDE:
            continue
        scanned.append(str(path.relative_to(config.HARBOR_ROOT)))
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant):
                continue
            value = node.value
            if isinstance(value, str):
                if any(sub in value for sub in FORBIDDEN_SUBSTRINGS):
                    violations.append(
                        {
                            "file": str(path.relative_to(config.HARBOR_ROOT)),
                            "line": node.lineno,
                            "kind": "dsn_literal",
                            "value": value,
                        }
                    )
                if value in FORBIDDEN_EXACT_STRINGS:
                    violations.append(
                        {
                            "file": str(path.relative_to(config.HARBOR_ROOT)),
                            "line": node.lineno,
                            "kind": "lock_app_name_literal",
                            "value": value,
                        }
                    )
            if isinstance(value, int) and not isinstance(value, bool):
                if value in FORBIDDEN_INTS:
                    violations.append(
                        {
                            "file": str(path.relative_to(config.HARBOR_ROOT)),
                            "line": node.lineno,
                            "kind": "pg_port_literal",
                            "value": value,
                        }
                    )
    return {
        "ok": not violations,
        "scanned_files": scanned,
        "forbidden": {
            "substrings": list(FORBIDDEN_SUBSTRINGS),
            "exact_strings": sorted(FORBIDDEN_EXACT_STRINGS),
            "ints": sorted(FORBIDDEN_INTS),
        },
        "violations": violations,
    }


def main() -> int:
    report = scan()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
