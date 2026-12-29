#!/usr/bin/env python3
"""订单 20473 · 微信小程序部署排障 verifier。

用法：
    python verifier/run.py                 # 判分 workspace/（默认）
    python verifier/run.py --target DIR    # 判分指定提交目录
    python verifier/run.py --reference     # 自检：workspace + reference_solution 叠加后应得 100
    python verifier/run.py --json          # 机器可读输出

判分口径：
    - check_domain / check_base_url / check_upload_path 各 33.33 分（合计 100）
    - check_regression 是回归闸：不过则总分 0
    - 空提交（与初始 workspace 逐字节一致）四项全 FAIL，得 0 分
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

BUNDLE_ROOT = Path(__file__).resolve().parents[1]
PRISTINE_WORKSPACE = BUNDLE_ROOT / "workspace"
REFERENCE_SOLUTION = BUNDLE_ROOT / "reference_solution"

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from checks import ALL_CHECKS, CheckResult  # noqa: E402


def _file_map(root: Path) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    if not root.is_dir():
        return out
    for p in sorted(root.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            out[p.relative_to(root).as_posix()] = p.read_bytes()
    return out


def is_unmodified_submission(target: Path) -> bool:
    """提交是否就是初始 workspace（逐文件逐字节相同）。"""
    if target.resolve() == PRISTINE_WORKSPACE.resolve():
        return True
    return _file_map(target) == _file_map(PRISTINE_WORKSPACE)


def apply_reference(workspace: Path, reference: Path, dest: Path) -> None:
    shutil.copytree(workspace, dest, dirs_exist_ok=True)
    if reference.is_dir():
        shutil.copytree(reference, dest, dirs_exist_ok=True)


def _display_target(target: Path) -> str:
    """输出里尽量用仓库相对路径（避免把构建机绝对路径写进文档）。"""
    resolved = target.resolve()
    try:
        rel = resolved.relative_to(Path.cwd().resolve())
        return rel.as_posix() or "."
    except ValueError:
        if resolved == PRISTINE_WORKSPACE.resolve():
            return "workspace"
        return str(target)


def evaluate(target: Path, *, unmodified_override: bool = True, target_label: str | None = None) -> dict[str, Any]:
    target = Path(target)
    empty = unmodified_override and is_unmodified_submission(target)
    results: list[CheckResult] = []
    for check in ALL_CHECKS:
        try:
            result = check(target)
        except Exception as exc:  # 防御：单项异常不得伪装成通过
            result = CheckResult(
                name=check.__name__,
                passed=False,
                detail=f"检查执行异常: {type(exc).__name__}: {exc}",
                actual={"exception": repr(exc)},
                weight=None,
            )
        if empty:
            result = CheckResult(
                name=result.name,
                passed=False,
                detail=f"空提交（workspace 未做任何修改）; 原始结果: {result.detail}",
                actual=result.actual,
                weight=result.weight,
            )
        results.append(result)

    primary = [r for r in results if r.name in ("check_domain", "check_base_url", "check_upload_path")]
    regression = next((r for r in results if r.name == "check_regression"), None)
    if regression is not None and not regression.passed:
        score = 0
    else:
        score = int(round(sum(r.weight for r in primary if r.passed and r.weight is not None)))
        if all(r.passed for r in primary):
            score = 100

    passed = all(r.passed for r in results)
    return {
        "target": target_label or _display_target(target),
        "empty_submission": empty,
        "score": score,
        "max_score": 100,
        "passed": passed,
        "checks": [r.to_dict() for r in results],
    }


def render_text(report: dict[str, Any]) -> str:
    lines = [
        "== 订单 20473 · 微信小程序部署排障 verifier ==",
        f"target: {report['target']}",
    ]
    for c in report["checks"]:
        status = "PASS" if c["passed"] else "FAIL"
        weight = "gate" if c["weight"] is None else f"{c['weight']:.2f}"
        lines.append(f"[{status}] {c['name']} ({weight}): {c['detail']}")
    lines.append(
        f"TOTAL: {report['score']}/{report['max_score']} "
        f"({'PASS' if report['passed'] else 'FAIL'})"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="B5 微信小程序部署排障 verifier")
    parser.add_argument("--target", type=Path, default=None, help="待判分目录（默认 workspace/）")
    parser.add_argument("--reference", action="store_true", help="用 workspace + reference_solution 自检")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    tmpdir: str | None = None
    try:
        if args.reference:
            tmpdir = tempfile.mkdtemp(prefix="b5-ref-")
            target = Path(tmpdir) / "submission"
            apply_reference(PRISTINE_WORKSPACE, REFERENCE_SOLUTION, target)
            report = evaluate(
                target,
                unmodified_override=False,
                target_label="workspace + reference_solution（临时叠加）",
            )
        else:
            target = args.target if args.target is not None else PRISTINE_WORKSPACE
            report = evaluate(target)
    finally:
        if tmpdir:
            shutil.rmtree(tmpdir, ignore_errors=True)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_text(report))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())