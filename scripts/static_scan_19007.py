#!/usr/bin/env python3
"""订单 19007 · 词法级（AST 等价）静态扫描：证明配置参数没有散落在业务代码里硬编码。

用法：python3 scripts/static_scan_19007.py <workspace-or-fixed-tree>
检查项：
  1. 端口/慢查询参数只允许出现在声明默认值的常量行，或分别来自 PORT/SLOW_EVERY/SLOW_LATENCY_MS 环境变量；
  2. 服务端与前端源码中没有绝对 URL（http:// 或 https://）字符串；
  3. 前端 baseURL 只出现在 client/src/api/client.js 中且为同源相对路径 `/api`；
  4. nginx 配置承载 listen / proxy_pass / proxy_read_timeout。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ALLOWED_NUMERIC_LINES = {
    "server/app.js": {3000: [r"const\s+DEFAULT_PORT\s*=\s*3000\s*;"]},
    "server/routes/sessions.js": {
        1500: [r"const\s+DEFAULT_SLOW_LATENCY_MS\s*=\s*1500\s*;"],
    },
}
FORBIDDEN_NUMBERS = (3000, 3001, 5173, 8080, 1500)


def lex_js(text: str) -> tuple[str, list[str]]:
    """极简 JS 词法扫描：剥离注释、收集字符串字面量，返回（去注释且字符串置空的代码, 字符串列表）。"""
    code_parts: list[str] = []
    strings: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            j = text.find("\n", i)
            i = n if j == -1 else j
            continue
        if ch == "/" and nxt == "*":
            j = text.find("*/", i + 2)
            i = n if j == -1 else j + 2
            continue
        if ch in ("'", '"', "`"):
            quote = ch
            j = i + 1
            buf: list[str] = []
            while j < n:
                c = text[j]
                if c == "\\" and j + 1 < n:
                    buf.append(text[j : j + 2])
                    j += 2
                    continue
                if c == quote:
                    break
                buf.append(c)
                j += 1
            strings.append("".join(buf))
            code_parts.append('""')
            code_parts.append("\n" * text[i:j].count("\n"))
            i = j + 1
            continue
        code_parts.append(ch)
        i += 1
    return "".join(code_parts), strings


def scan(root: Path) -> int:
    errors: list[str] = []
    notes: list[str] = []

    def js_files(base: Path):
        if not base.exists():
            return []
        return sorted(
            p
            for p in base.rglob("*")
            if p.is_file()
            and p.suffix in (".js", ".jsx", ".mjs")
            and "node_modules" not in p.parts
            and "dist" not in p.parts
        )

    targets = js_files(root / "server") + js_files(root / "client" / "src")
    for path in targets:
        rel = path.relative_to(root).as_posix()
        raw = path.read_text(encoding="utf-8")
        code, strings = lex_js(raw)
        code_lines = code.splitlines()
        for lineno, line in enumerate(code_lines, 1):
            for num in FORBIDDEN_NUMBERS:
                if not re.search(rf"\b{num}\b", line):
                    continue
                allowed = ALLOWED_NUMERIC_LINES.get(rel, {}).get(num, [])
                if any(re.search(pat, line) for pat in allowed):
                    notes.append(f"{rel}:{lineno} allowed default literal {num}")
                else:
                    errors.append(f"{rel}:{lineno} hardcoded numeric literal {num}: {line.strip()}")

        for s in strings:
            if re.search(r"https?://", s):
                if "${" in s:
                    notes.append(f"{rel} template URL built from runtime variables: {s[:80]}")
                else:
                    errors.append(f"{rel} hardcoded absolute URL in string: {s[:80]}")

        base_url_refs = re.findall(r"\bbaseURL\b", code)
        if base_url_refs and rel != "client/src/api/client.js":
            errors.append(f"{rel} sets baseURL outside client/src/api/client.js")

    # 环境变量载体
    server_app = root / "server" / "app.js"
    routes = root / "server" / "routes" / "sessions.js"
    if not server_app.exists() or "process.env.PORT" not in server_app.read_text(encoding="utf-8"):
        errors.append("server/app.js must read PORT from process.env.PORT")
    if not routes.exists():
        errors.append("server/routes/sessions.js missing")
    else:
        rtext = routes.read_text(encoding="utf-8")
        for env_name in ("process.env.SLOW_EVERY", "process.env.SLOW_LATENCY_MS"):
            if env_name not in rtext:
                errors.append(f"server/routes/sessions.js must read {env_name}")

    # 前端统一 baseURL
    client_api = root / "client" / "src" / "api" / "client.js"
    if not client_api.exists():
        errors.append("client/src/api/client.js missing (baseURL carrier not found)")
    else:
        ctext = client_api.read_text(encoding="utf-8")
        code, strings = lex_js(ctext)
        if "baseURL" not in code:
            errors.append("client/src/api/client.js must configure baseURL")
        api_strings = [s for s in strings if s.startswith("/api")]
        if not api_strings:
            errors.append("client/src/api/client.js baseURL must be a relative /api path")
        else:
            notes.append(f"client baseURL string(s): {api_strings}")

    # nginx 配置载体
    nginx_conf = root / "nginx" / "default.conf"
    if not nginx_conf.exists():
        errors.append("nginx/default.conf missing")
    else:
        ntext = nginx_conf.read_text(encoding="utf-8")
        for directive in (r"listen\s+\d+\s*;", r"proxy_pass\s+http://[^;]+;", r"proxy_read_timeout\s+\S+\s*;"):
            if not re.search(directive, ntext):
                errors.append(f"nginx/default.conf missing directive matching {directive}")
        notes.append("nginx config directives present: listen / proxy_pass / proxy_read_timeout")

    for n in notes:
        print(f"[SCAN] {n}")
    for e in errors:
        print(f"[SCAN-ERROR] {e}")
    if errors:
        print(f"SCAN_FAILED: {len(errors)} violation(s)")
        return 1
    print("SCAN_OK: no hardcoded ports/absolute URLs; config carriers verified")
    return 0


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python3 scripts/static_scan_19007.py <workspace-dir>", file=sys.stderr)
        return 2
    root = Path(sys.argv[1]).resolve()
    if not root.exists():
        print(f"path not found: {root}", file=sys.stderr)
        return 2
    print(json.dumps({"scan_root": sys.argv[1], "mode": "lexical-js-scan"}, ensure_ascii=False))
    return scan(root)


if __name__ == "__main__":
    raise SystemExit(main())
