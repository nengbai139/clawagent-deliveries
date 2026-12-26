"""AST 扫描：证明 solution/src 中数据库连接串、端口、凭据与调优参数均未硬编码。

规则：
1. 除 config.py 外，不允许出现连接串 / 主机 / 端口 / 密码形态的字符串常量。
2. 除 config.py 外，不允许读取 os.environ（参数统一由 config.Settings 承载）。
3. psycopg2.connect 的实参必须是 config 提供的 settings.database_url，不能是字面量。
4. 不允许在 config.py 之外出现锁超时等调优字面量（如 "5000ms"）。
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent / "solution" / "src"

FORBIDDEN_STRINGS = (
    re.compile(r"postgres(ql)?://"),
    re.compile(r"127\.0\.0\.1|localhost"),
    re.compile(r":55433\b"),
    re.compile(r"password\s*=", re.IGNORECASE),
    re.compile(r"^\d+ms$"),
)


def _is_forbidden_string(value: str) -> bool:
    return any(pattern.search(value) for pattern in FORBIDDEN_STRINGS)


def scan_file(path: Path) -> list[str]:
    findings: list[str] = []
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    is_config = path.name == "config.py"
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if not is_config and _is_forbidden_string(node.value):
                findings.append(
                    f"{path.name}:{node.lineno}: hardcoded literal {node.value!r}"
                )
        if not is_config:
            if (
                isinstance(node, ast.Attribute)
                and node.attr in {"environ", "getenv"}
                and isinstance(node.value, ast.Name)
                and node.value.id == "os"
            ):
                findings.append(
                    f"{path.name}:{node.lineno}: reads environment outside config.py"
                )
            if isinstance(node, ast.Call):
                func = node.func
                is_psycopg2_connect = (
                    isinstance(func, ast.Attribute)
                    and func.attr == "connect"
                    and isinstance(func.value, ast.Name)
                    and func.value.id == "psycopg2"
                )
                if is_psycopg2_connect:
                    if node.keywords or not node.args:
                        findings.append(
                            f"{path.name}:{node.lineno}: psycopg2.connect() must take settings.database_url"
                        )
                    else:
                        arg = node.args[0]
                        rendered = ast.unparse(arg)
                        if rendered != "settings.database_url":
                            findings.append(
                                f"{path.name}:{node.lineno}: psycopg2.connect() argument is {rendered!r}, expected 'settings.database_url'"
                            )
    return findings


def main() -> int:
    files = sorted(SRC_DIR.glob("*.py"))
    findings: list[str] = []
    for path in files:
        findings.extend(scan_file(path))
    print(f"scanned_files={len(files)}")
    for path in files:
        print(f"  {path.name}")
    print(f"findings={len(findings)}")
    for finding in findings:
        print(f"  VIOLATION {finding}")
    print("RESULT: PASS" if not findings else "RESULT: FAIL")
    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
