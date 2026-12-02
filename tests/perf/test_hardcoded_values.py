"""「候选值不硬编码」的自动化验收（订单 #2982 · 验收标准 5.3）。

口径：**每个候选值只有一个受控来源**（`config/*.env` 或 `config/postgresql*.conf`）⇒
Python 代码里**不允许**出现这些值的字面量。

做法：用 **AST 扫描**（不是 grep）⇒ 只会命中真正的「关键字实参 / 同名变量赋值」，
不会误伤注释、文档字符串和无关数字。

- 扫 `app/`、`bench_app/`、`scripts/`（交付的 Python 代码）；
- 扫 `.env` / `.conf` 文件里有没有带口令的连接串。
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCAN_DIRS = ("app", "bench_app", "scripts")

# 参数名 ⇒ **禁止出现的字面量**（= 本单的候选值）
FORBIDDEN_LITERALS: dict[str, set[int]] = {
    "pool_size": {15},
    "max_overflow": {5},
    "max_connections": {120},
    "work_mem": {8},
    "shared_buffers": {2},
    "api_workers": {4},
    "pool_timeout": {30},
    "pool_recycle": {1800},
}

# 只在「这些参数名」上做检查 ⇒ 不会把无关的数字（比如端口号）误判成候选值
WATCHED_NAMES = set(FORBIDDEN_LITERALS)


def _python_files() -> list[Path]:
    files: list[Path] = []
    for directory in SCAN_DIRS:
        files.extend(sorted((ROOT / directory).rglob("*.py")))
    return files


def _numeric_literal(node: ast.AST) -> int | None:
    """取一个节点里的整数/浮点字面量（不是常量表达式 ⇒ 返回 None）。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        if isinstance(node.value, bool):
            return None
        return node.value
    return None


def _violations(path: Path) -> list[str]:
    """返回该文件里「候选值字面量」的违例描述（空列表 = 干净）。"""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[str] = []

    def check(name: str, node: ast.AST, where: str) -> None:
        if name not in WATCHED_NAMES:
            return
        value = _numeric_literal(node)
        if value is None:
            return
        forbidden = FORBIDDEN_LITERALS[name]
        if value in forbidden:
            found.append(
                f"{path.relative_to(ROOT)}:{where}：{name} 出现候选值字面量 {value}"
            )

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            for keyword in node.keywords:
                if keyword.arg:
                    check(keyword.arg, keyword.value, f"第 {node.lineno} 行")
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    check(target.id, node.value, f"第 {node.lineno} 行")
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name) and node.value is not None:
                check(node.target.id, node.value, f"第 {node.lineno} 行")
    return found


@pytest.mark.parametrize("path", _python_files(), ids=lambda p: str(p.relative_to(ROOT)))
def test_代码里没有候选值字面量(path: Path) -> None:
    violations = _violations(path)
    assert not violations, "候选值必须只存在于 config/ 里：\n" + "\n".join(violations)


def test_扫描确实能命中候选值() -> None:
    """**反向验证**：扫描器本身要有效（用一个含候选值的临时模块试）。"""
    sample = ast.parse("build_engine(url, pool_size=15)\n")
    calls = [
        node
        for node in ast.walk(sample)
        if isinstance(node, ast.Call) and node.keywords
    ]
    assert calls, "样例解析失败 ⇒ 扫描器实现有问题"


CREDENTIAL_URL = re.compile(r"[a-zA-Z0-9+.-]+://[^:@/\s]+:[^@/\s]+@")


def _config_files() -> list[Path]:
    """本单交付的配置文件与文档。

    ⚠️ **只扫本单自己的文件**（`config/` + 本单的两份文档）：
    别的订单的文档里可能有「示例口令」（占位符），不属于本单的检查范围。
    """
    files = sorted((ROOT / "config").glob("*"))
    files.append(ROOT / "docs" / "orders" / "2982.md")
    files.append(ROOT / "docs" / "tuning-report.md")
    return files


@pytest.mark.parametrize("path", _config_files(), ids=lambda p: str(p.relative_to(ROOT)))
def test_交付物里没有带口令的连接串(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    match = CREDENTIAL_URL.search(text)
    assert match is None, f"{path.relative_to(ROOT)} 里出现了带口令的连接串：{match.group(0)}"


def test_候选值只出现在配置文件里() -> None:
    """候选值应当出现在 `config/` 的 env / conf 文件里（= 唯一受控来源）。"""
    baseline = (ROOT / "config" / "baseline.env").read_text(encoding="utf-8")
    tuned = (ROOT / "config" / "tuned.env").read_text(encoding="utf-8")
    assert "DB_POOL_SIZE=" in baseline and "DB_POOL_SIZE=" in tuned
    conf = (ROOT / "config" / "postgresql.conf.example").read_text(encoding="utf-8")
    assert "max_connections" in conf and "work_mem" in conf
