#!/usr/bin/env python3
"""Compare LICENSE.md against the real license fields of installed npm packages."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def load_deps(project_dir: Path) -> dict[str, str]:
    pkg = json.loads((project_dir / "package.json").read_text(encoding="utf-8"))
    names = sorted(set(pkg.get("dependencies", {})) | set(pkg.get("devDependencies", {})))
    result: dict[str, str] = {}
    for name in names:
        meta_path = project_dir / "node_modules" / name / "package.json"
        if not meta_path.exists():
            raise FileNotFoundError(f"missing installed package: {name} ({meta_path})")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        lic = meta.get("license")
        if isinstance(lic, dict):
            lic = lic.get("type")
        result[name] = str(lic or "UNKNOWN")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", default="./workspace")
    parser.add_argument("--reference", default="./reference")
    parser.add_argument("--license-file", default="LICENSE.md")
    args = parser.parse_args()

    license_text = Path(args.license_file).read_text(encoding="utf-8")
    failures: list[str] = []

    for project in (Path(args.workspace), Path(args.reference)):
        deps = load_deps(project)
        for name, lic in deps.items():
            row_has_name = f"`{name}`" in license_text
            row_has_lic = f"| {lic} |" in license_text
            if not (row_has_name and row_has_lic):
                failures.append(f"{project.name}: {name} ({lic}) not matched in {args.license_file}")
        print(f"[license] {project.name}: checked {len(deps)} direct packages -> {json.dumps(deps, ensure_ascii=False)}")

    required_phrases = [
        "AI 模型训练",
        "评测",
        "改写",
        "不含真实生产数据",
        "虚构",
    ]
    for phrase in required_phrases:
        if phrase not in license_text:
            failures.append(f"missing required statement: {phrase}")

    if failures:
        for f in failures:
            print(f"[FAIL] {f}")
        return 1
    print("[PASS] LICENSE.md matches npm dependency licenses and grants training/eval/rewrite rights")
    return 0


if __name__ == "__main__":
    sys.exit(main())
