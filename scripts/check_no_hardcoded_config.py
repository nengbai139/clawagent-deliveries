"""AST 扫描：证明「配置没有硬编码在业务代码里」。

用法：
    python3 scripts/check_no_hardcoded_config.py

扫什么（业务代码 `app/` 全部 .py）：

1. **连接串字面量**：形如 `postgresql+psycopg://…`、`postgres://…`、`redis://…`、
   `mysql://…` 的字符串常量 —— 一律不允许出现在业务代码里
   （唯一例外：`app/core/config.py` 里那两条**本地默认值**，它们会被环境变量覆盖）。
2. **报备域可调参数的魔法数**：`app/ref/` 与 `app/api/ref/` 里不允许出现
   字面量 `20`（每日限额）、`30`（保护期天数）、`8`（日切偏移）、
   `"2026-01"`（规则版本）—— ⇒ 这些值只能从 `Settings` 上读
   （⇒ 环境变量覆盖 ⇒ 改环境变量即生效）。
3. **限额读取路径**：确认 `app/ref/service.py` 读的是
   `settings.ref_daily_report_limit`（⇒ 没有把 20 写死）。

退出码 0 = 全部通过；1 = 有违规（CI/precheck 可直接用）。
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "app"

# 连接串字面量的识别特征
URL_SCHEMES = (
    "postgresql+psycopg://",
    "postgresql+psycopg2://",
    "postgresql://",
    "postgres://",
    "redis://",
    "rediss://",
    "mysql://",
    "mariadb://",
    "sqlite+pysqlite://",
    "sqlite://",
)

# 允许出现默认值的文件（本地开发的兜底默认值，环境变量可覆盖）
DEFAULT_URL_ALLOWLIST = {ROOT / "app" / "core" / "config.py"}

# 报备域参数：值 → (用途, 只允许出现的文件)
FORBIDDEN_LITERALS: dict[object, tuple[str, set[Path]]] = {
    20: ("每日报备限额", {ROOT / "app" / "ref", ROOT / "app" / "api" / "ref"}),
    30: ("保护期天数", {ROOT / "app" / "ref", ROOT / "app" / "api" / "ref"}),
    8: ("报备日切分偏移", {ROOT / "app" / "ref", ROOT / "app" / "api" / "ref"}),
    "2026-01": ("规则版本", {ROOT / "app" / "ref", ROOT / "app" / "api" / "ref"}),
}


def _in(path: Path, roots: set[Path]) -> bool:
    return any(path == r or r in path.parents for r in roots)


def _string_constants(tree: ast.AST):
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node


def scan_urls() -> list[str]:
    problems: list[str] = []
    for path in sorted(APP_DIR.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in _string_constants(tree):
            value = node.value
            if not value.startswith(URL_SCHEMES):
                continue
            rel = path.relative_to(ROOT)
            if path in DEFAULT_URL_ALLOWLIST:
                problems.append(
                    f"[允许·默认值] {rel}:{node.lineno} {value!r}（环境变量可覆盖）"
                )
                continue
            problems.append(f"[违规] {rel}:{node.lineno} 硬编码连接串 {value!r}")
    return problems


def scan_forbidden_literals() -> list[str]:
    problems: list[str] = []
    for path in sorted(APP_DIR.rglob("*.py")):
        roots = {
            r
            for r in FORBIDDEN_LITERALS.values()
            for r in r[1]
        }
        if not _in(path, roots):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        rel = path.relative_to(ROOT)
        # 分页大小这类**与业务参数无关**的常量不算硬编码
        allowed_names = {"DEFAULT_PAGE_SIZE", "MAX_PAGE_SIZE"}
        exempt_lines = {
            node.lineno
            for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
            and any(
                isinstance(t, ast.Name) and t.id in allowed_names
                for t in node.targets
            )
        }
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant):
                continue
            if node.lineno in exempt_lines:
                continue
            for literal, (what, allowed) in FORBIDDEN_LITERALS.items():
                if node.value == literal and isinstance(node.value, type(literal)):
                    if not _in(path, allowed):
                        continue
                    # 规则版本字面量：允许出现在 app/core/config.py 之外的
                    # 报备域以外的默认值定义里，只在报备域里禁
                    if literal == "2026-01":
                        problems.append(
                            f"[违规] {rel}:{node.lineno} 硬编码{what} {literal!r}"
                        )
                    elif isinstance(literal, int):
                        problems.append(
                            f"[违规] {rel}:{node.lineno} 硬编码{what} {literal}"
                        )
    return problems


def scan_limit_source() -> list[str]:
    """确认限流读的是 `settings.ref_daily_report_limit`（不是写死的 20）。"""
    path = ROOT / "app" / "ref" / "service.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    hits = [
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and node.attr == "ref_daily_report_limit"
    ]
    if not hits:
        return ["[违规] app/ref/service.py 没有读 settings.ref_daily_report_limit"]
    return []


def main() -> int:
    url_problems = scan_urls()
    literal_problems = scan_forbidden_literals()
    limit_problems = scan_limit_source()

    print("=== ① 连接串字面量扫描（app/**/*.py）===")
    if url_problems:
        for line in url_problems:
            print(line)
    else:
        print("（无）")

    print()
    print("=== ② 报备域参数魔法数扫描（app/ref/**, app/api/ref/**）===")
    if literal_problems:
        for line in literal_problems:
            print(line)
    else:
        print("（无）")

    print()
    print("=== ③ 每日限额的读取路径 ===")
    if limit_problems:
        for line in limit_problems:
            print(line)
    else:
        print("（无）app/ref/service.py 读 settings.ref_daily_report_limit（来自环境变量）")

    violations = [
        line
        for line in url_problems + literal_problems + limit_problems
        if line.startswith("[违规]")
    ]
    print()
    print(f"违规条数：{len(violations)}")
    if violations:
        print("结论：不通过")
        return 1
    print("结论：通过（业务代码里没有硬编码的连接串/限流参数）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
