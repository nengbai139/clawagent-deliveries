"""验收标准 7 + 配置载体：报告随仓库提交；保留期 / 密钥不硬编码（AST 扫描证明）。"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_reports_exist_and_nonempty():
    for name in ("dependency_scan.md", "owasp_top10.md", "pentest_self_report.md"):
        p = ROOT / "reports" / name
        assert p.exists(), f"缺少报告 {name}"
        assert p.read_text(encoding="utf-8").strip(), f"报告 {name} 为空"


def test_retention_days_not_hardcoded():
    """保留期 90 / 30 / 24 必须来自 RetentionConfig，不能硬编码在清理逻辑里。"""
    src = (ROOT / "app" / "security" / "retention.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name in {"run_cleanup", "compute_retention_until", "_purge_candidate"}:
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Constant) and sub.value in {90, 30, 24}:
                        raise AssertionError(
                            f"{node.name} 中硬编码了保留期数值 {sub.value!r}（应来自 RetentionConfig）"
                        )


def test_vault_key_not_hardcoded():
    """密钥不得写死在源码里（应来自 KMS，运行时生成 / 注入）。"""
    src = (ROOT / "app" / "security" / "vault.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            # base64(32B)=44 字符；hex(32B)=64 字符 —— 都不是正常源码字符串
            if len(node.value) in {44, 64} and all(c in "0123456789abcdefABCDEF+/=" for c in node.value):
                raise AssertionError("vault.py 中发现疑似硬编码密钥字符串")


def test_direct_deps_have_no_banned_license():
    """直接依赖不得使用 GPL / AGPL（用扫描脚本复跑，退出码 0）。"""
    import subprocess
    import sys

    r = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "scan_dependencies.py")],
        capture_output=True, text=True, timeout=300,
    )
    assert r.returncode == 0, f"依赖扫描发现禁止许可证：\n{r.stdout}\n{r.stderr}"
