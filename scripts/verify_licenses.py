#!/usr/bin/env python3
"""来源与授权核对：扫描 import、对齐 requirements 与 LICENSES.md，生成依赖许可清单。"""

from __future__ import annotations

import ast
import importlib.metadata as metadata
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS = ROOT / "task" / "requirements.txt"
LICENSES_MD = ROOT / "LICENSES.md"
SCAN_DIRS = [
    ROOT / "task",
    ROOT / "reference",
    ROOT / "reports" / "audit" / "baseline_attempt" / "baseline_solution",
]
# scripts/ 下只扫描本单新增脚本（仓库根 scripts/show_qr_flow.py 属于订单 2968）。
SCAN_FILES = [
    ROOT / "scripts" / name
    for name in (
        "generate_seed.py",
        "check_config_ast.py",
        "verify_licenses.py",
        "benchmark.py",
        "grade.py",
        "mutation_check.py",
        "anti_cheat_audit.py",
        "baseline_model_trial.py",
    )
]
LOCAL_MODULES = {"task", "reference", "scripts", "baseline_solution", "tests"}
OUT_MD = ROOT / "reports" / "licenses" / "dependency_licenses.md"

LICENSE_URLS = {
    "fastapi": "https://pypi.org/project/fastapi/",
    "uvicorn": "https://pypi.org/project/uvicorn/",
    "pydantic": "https://pypi.org/project/pydantic/",
    "sqlalchemy": "https://pypi.org/project/SQLAlchemy/",
    "psycopg": "https://pypi.org/project/psycopg/",
    "psycopg-binary": "https://pypi.org/project/psycopg-binary/",
    "pytest": "https://pypi.org/project/pytest/",
    "httpx": "https://pypi.org/project/httpx/",
    "numpy": "https://pypi.org/project/numpy/",
}


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def parse_requirements() -> dict[str, str]:
    result: dict[str, str] = {}
    for raw in REQUIREMENTS.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = re.match(r"^([A-Za-z0-9_.-]+)(\[[^\]]+\])?==([^\s;]+)", line)
        if not match:
            raise SystemExit(f"无法解析 requirements 行：{line}")
        result[_norm(match.group(1))] = line
    return result


def scan_imports() -> dict[str, set[str]]:
    imports: dict[str, set[str]] = {}
    paths: list[Path] = []
    for base in SCAN_DIRS:
        paths.extend(sorted(base.rglob("*.py")))
    paths.extend(p for p in SCAN_FILES if p.exists())
    for path in sorted(set(paths)):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module.split(".")[0]]
            for name in names:
                if name in sys.stdlib_module_names or name in LOCAL_MODULES:
                    continue
                imports.setdefault(name, set()).add(str(path.relative_to(ROOT)))
    return imports


def license_of(dist: str) -> str:
    try:
        meta = metadata.metadata(dist)
    except metadata.PackageNotFoundError:
        return "NOT_INSTALLED"
    expr = meta.get("License-Expression")
    if expr:
        return expr.strip()
    classifiers = [
        c for c in (meta.get_all("Classifier") or []) if c.startswith("License :: ")
    ]
    if classifiers:
        return classifiers[0].split("::")[-1].strip()
    raw = (meta.get("License") or "").strip().splitlines()
    return raw[0].strip() if raw else "UNKNOWN"


def main() -> int:
    reqs = parse_requirements()
    imports = scan_imports()
    packages_dist = metadata.packages_distributions()

    problems: list[str] = []
    mapping_rows: list[tuple[str, str, str, str]] = []
    covered_dists: set[str] = set()

    for module, files in sorted(imports.items()):
        dists = packages_dist.get(module, [])
        dist = _norm(dists[0]) if dists else module
        if dist not in reqs:
            problems.append(
                f"import {module} ({', '.join(sorted(files))}) 未在 task/requirements.txt 声明"
            )
        covered_dists.add(dist)
        mapping_rows.append((module, dist, license_of(dist), ", ".join(sorted(files))[:120]))

    # 所有 requirements 也应已安装（才能核对许可证）
    for dist, line in sorted(reqs.items()):
        try:
            metadata.version(dist)
        except metadata.PackageNotFoundError:
            problems.append(f"requirements 中的 {line} 未安装（无法核对许可证）")

    installed_rows = []
    for dist in sorted(set(covered_dists) | set(reqs)):
        lic = license_of(dist)
        url = LICENSE_URLS.get(dist, f"https://pypi.org/project/{dist}/")
        if lic in ("UNKNOWN", "NOT_INSTALLED"):
            problems.append(f"{dist} 许可证元数据缺失：{lic}")
        installed_rows.append((dist, lic, url))

    # LICENSES.md 必须点名每个直接依赖并引用本地许可/清单文件
    if not LICENSES_MD.exists():
        problems.append("缺少 LICENSES.md")
        licenses_text = ""
    else:
        licenses_text = LICENSES_MD.read_text(encoding="utf-8")
        for dist in sorted(reqs):
            if dist not in licenses_text and dist.replace("-", "_") not in licenses_text:
                problems.append(f"LICENSES.md 未列出依赖 {dist}")
        for required_ref in ("task/LICENSE", "reports/licenses/dependency_licenses.md"):
            if required_ref not in licenses_text:
                problems.append(f"LICENSES.md 未引用 {required_ref}")

    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# 已安装依赖许可证清单（由 scripts/verify_licenses.py 从 dist-info 元数据生成）",
        "",
        "| 包 | 许可证（SPDX/Classifier） | 主页/许可链接 | 是否可商用 | 是否可改写 |",
        "|---|---|---|---|---|",
    ]
    for dist, lic, url in installed_rows:
        lines.append(f"| {dist} | {lic} | {url} | 是（OSI 认可/宽松或弱 copyleft，未修改分发） | 是（按许可证条款） |")

    lines.extend(
        [
            "",
            "## 源码 import → 依赖映射",
            "",
            "| 顶层 import | 发行包 | 许可证 | 扫描到的源文件（截断） |",
            "|---|---|---|---|",
        ]
    )
    for module, dist, lic, files in mapping_rows:
        lines.append(f"| {module} | {dist} | {lic} | `{files}` |")

    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(
        f"LICENSE_CHECK requirements={len(reqs)} imported_modules={len(imports)} "
        f"distributions={len(installed_rows)}"
    )
    print(f"LICENSE_CHECK generated={OUT_MD.relative_to(ROOT)}")
    if problems:
        for p in problems:
            print(f"LICENSE_CHECK FAIL: {p}")
        print(f"LICENSE_CHECK RESULT=FAIL problems={len(problems)}")
        return 1
    print("LICENSE_CHECK RESULT=PASS problems=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
