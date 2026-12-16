#!/usr/bin/env python3
"""AST 扫描：证明章节参数/品牌样式来自 proposal_sections.yaml，不是写死在代码里。

用法：
    python scripts/audit_proposal_config.py

检查项：
    1. validate_proposal_sections.py / scan_sample.py / scripts/build_proposal_docs.py
       中没有写死数据库/Redis 连接串或密钥字面量；
    2. 校验脚本里没有写死 YAML 中的 section_key、title、word_limit 数值；
    3. 文档生成脚本里没有写死 YAML 中 brand_style_stub 的颜色与字体字面量；
    4. 校验脚本通过 yaml.safe_load 读取 proposal_sections.yaml；
    5. 生成脚本读取 brand_style_stub 配置段。

退出码：PASS ⇒ 0；任一检查失败 ⇒ 1。
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "proposal_sections.yaml"
FILES = {
    "validator": ROOT / "validate_proposal_sections.py",
    "scanner": ROOT / "scan_sample.py",
    "builder": ROOT / "scripts" / "build_proposal_docs.py",
}

URL_OR_SECRET_RE = re.compile(
    r"(?i)(postgres(?:ql)?(?:\+\w+)?://|redis(?:s)?://|mysql://|mongodb://|sqlite:|"
    r"BEGIN [A-Z ]*PRIVATE KEY|password\s*=|secret\s*=\s*['\"])"
)


def _docstring_nodes(tree: ast.AST) -> set[int]:
    nodes: set[int] = set()
    for parent in ast.walk(tree):
        if isinstance(parent, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = getattr(parent, "body", None)
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                if isinstance(body[0].value.value, str):
                    nodes.add(id(body[0].value))
    return nodes


def _constants(tree: ast.AST) -> list[ast.Constant]:
    docstrings = _docstring_nodes(tree)
    out: list[ast.Constant] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and id(node) not in docstrings:
            out.append(node)
    return out


def _has_call(tree: ast.AST, attr_name: str) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == attr_name:
                return True
    return False


def _has_string(tree: ast.AST, value: str) -> bool:
    return any(isinstance(c.value, str) and c.value == value for c in _constants(tree))


def main() -> int:
    config: dict[str, Any] = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    section_keys = [s["section_key"] for s in config["sections"]]
    titles = [s["title"] for s in config["sections"]]
    word_limits = [s["word_limit"] for s in config["sections"]]
    brand = config["brand_style_stub"]
    brand_tokens = [
        brand["primary_color"],
        brand["accent_color"],
        brand["body_font_east_asia"],
        brand["body_font_latin"],
        brand["heading_font_east_asia"],
        brand["heading_font_latin"],
    ]

    trees: dict[str, ast.AST] = {}
    for name, path in FILES.items():
        trees[name] = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

    failures: list[str] = []

    url_hits: list[str] = []
    for name, tree in trees.items():
        for const in _constants(tree):
            if isinstance(const.value, str) and URL_OR_SECRET_RE.search(const.value):
                url_hits.append(f"{name}:{const.lineno}:{const.value!r}")
    if url_hits:
        failures.append(f"发现连接串/密钥字面量: {url_hits}")

    validator_tree = trees["validator"]
    v_strings = {c.value for c in _constants(validator_tree) if isinstance(c.value, str)}
    v_ints = {c.value for c in _constants(validator_tree) if isinstance(c.value, int) and not isinstance(c.value, bool)}
    key_hits = sorted(set(section_keys) & v_strings)
    title_hits = sorted(set(titles) & v_strings)
    limit_hits = sorted(set(word_limits) & v_ints)
    if key_hits:
        failures.append(f"校验脚本写死了 section_key: {key_hits}")
    if title_hits:
        failures.append(f"校验脚本写死了章节标题: {title_hits}")
    if limit_hits:
        failures.append(f"校验脚本写死了 word_limit: {limit_hits}")

    builder_tree = trees["builder"]
    b_strings = {c.value for c in _constants(builder_tree) if isinstance(c.value, str)}
    brand_hits = sorted(set(brand_tokens) & b_strings)
    if brand_hits:
        failures.append(f"生成脚本写死了品牌样式令牌: {brand_hits}")

    loader_ok = _has_call(validator_tree, "safe_load") and _has_string(
        validator_tree, "proposal_sections.yaml"
    )
    if not loader_ok:
        failures.append("校验脚本未通过 yaml.safe_load 读取 proposal_sections.yaml")

    brand_config_ok = _has_call(builder_tree, "safe_load") and _has_string(
        builder_tree, "brand_style_stub"
    )
    if not brand_config_ok:
        failures.append("生成脚本未读取 brand_style_stub 配置段")

    print(f"audit: scanned {len(FILES)} files (AST): {', '.join(FILES)}")
    print(f"audit: connection-string/secret literals = {len(url_hits)}")
    print(f"audit: YAML section_key literals in validator = {len(key_hits)} ({len(section_keys)} keys checked)")
    print(f"audit: YAML title literals in validator = {len(title_hits)} ({len(titles)} titles checked)")
    print(f"audit: YAML word_limit literals in validator = {len(limit_hits)} ({len(word_limits)} limits checked)")
    print(f"audit: brand color/font literals in builder = {len(brand_hits)} ({len(brand_tokens)} tokens checked)")
    print(f"audit: config loader present in validator = {loader_ok}")
    print(f"audit: brand_style_stub read in builder = {brand_config_ok}")
    if failures:
        for failure in failures:
            print(f"FAIL: {failure}", file=sys.stderr)
        print("result: FAIL")
        return 1
    print("result: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
