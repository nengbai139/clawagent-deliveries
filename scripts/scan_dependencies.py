#!/usr/bin/env python3
"""依赖扫描：检查直接依赖的许可证（禁止 GPL / AGPL）+ 输出版本。

产出一段可复核的扫描结果到 stdout；reports/dependency_scan.md 里的数字即由此得来。
若安装了 pip-audit，则追加 OSV 漏洞扫描结果。
"""

from __future__ import annotations

import importlib.metadata
import subprocess
import sys

# 直接依赖（与 pyproject.toml / requirements.txt 对齐）
DIRECT_DEPS = [
    "fastapi", "uvicorn", "sqlalchemy", "redis", "pydantic",
    "pytest", "httpx", "fakeredis", "cryptography", "freezegun", "alembic",
]

# 许可白名单（MIT / Apache-2.0 / BSD / PostgreSQL 及常见等价写法）
_ALLOWED = ("MIT", "Apache", "BSD", "PSF", "PostgreSQL", "ISC", "Mozilla", "Python", "ZPL", "HPND")
_BANNED = ("GPL", "AGPL", "LGPL")


def _license_of(dist) -> str:
    # Python 3.10+ 元数据可能带 License 表达式；老版本在 classifiers 里
    try:
        text = dist.metadata.get("License-Expression") or dist.metadata.get("License") or ""
    except Exception:  # noqa: BLE001
        text = ""
    if not text:
        for clf in dist.metadata.get_all("Classifier") or []:
            if clf.startswith("License ::"):
                text = clf.split("::", 1)[1].strip()
                break
    return text


def main() -> int:
    rows = []
    for name in DIRECT_DEPS:
        try:
            dist = importlib.metadata.distribution(name)
        except importlib.metadata.PackageNotFoundError:
            print(f"!! 未安装：{name}")
            continue
        lic = _license_of(dist)
        rows.append((name, dist.version, lic))
        flag = ""
        if any(b in lic.upper() for b in _BANNED):
            flag = "  <== 禁止（GPL/AGPL）"
        print(f"{name}=={dist.version}  license={lic or '未知'}{flag}")

    banned = [r for r in rows if any(b in r[2].upper() for b in _BANNED)]
    print(f"\n直接依赖 {len(rows)} 个；禁止许可证：{len(banned)} 个")

    # 若可用，追加 pip-audit 漏洞扫描
    try:
        r = subprocess.run(
            [sys.executable, "-m", "pip_audit", "--format", "columns"],
            capture_output=True, text=True, timeout=600,
        )
        print("\n[pip-audit]\n" + (r.stdout or r.stderr))
    except Exception as exc:  # noqa: BLE001
        print(f"\n[pip-audit] 未运行（{exc}）")

    return 1 if banned else 0


if __name__ == "__main__":
    raise SystemExit(main())
