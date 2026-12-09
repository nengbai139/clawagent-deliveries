"""证明「字段级字数约束没有硬编码在代码里」。

用 AST 扫描 enforcement 代码（checker.py / composer.py），确认其中**没有**以
数字字面量 20/30/200/6 直接做长度比较 ⇒ 约束值只来自
config/ops/notice_templates.yaml（加载进 NoticeTemplateConfig）。
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENFORCEMENT_FILES = [
    ROOT / "app" / "ops" / "notice" / "checker.py",
    ROOT / "app" / "ops" / "notice" / "composer.py",
]
LIMIT_LITERALS = {20, 30, 200, 6}


def _hardcoded_limit_comparisons(path: Path) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    hits: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            for comparator in node.comparators:
                if isinstance(comparator, ast.Constant) and comparator.value in LIMIT_LITERALS:
                    hits.append((node.lineno, ast.dump(node)))
    return hits


def test_length_limits_not_hardcoded():
    """checker.py / composer.py 里不得用 20/30/200/6 做硬编码长度比较。"""
    for path in ENFORCEMENT_FILES:
        hits = _hardcoded_limit_comparisons(path)
        assert hits == [], f"{path.name} 里出现硬编码字数限制：{hits}"
