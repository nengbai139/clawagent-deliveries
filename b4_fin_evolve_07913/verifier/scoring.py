"""判分汇总。

规则（与 TASK.md / docs/orders/16926.md 一致）：
- 4 项检查：migration / cross_module / concurrency / rollback；
- 总分 100 当且仅当 4 项全部通过；任一失败即 0（硬门槛，不做部分分）；
- 空提交（workspace 未改动）必须得 0 分，参考解必须得 100 分；
- 分数完全由对候选代码的真实执行结果计算，不含任何按路径/文件名的硬编码分支。
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from verifier import checks

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
CHECK_SEQUENCE = ("migration", "cross_module", "concurrency", "rollback")


def materialize_overlay(overlay_dir: Path | None) -> Path:
    """把 overlay_dir（如 reference_solution/）覆盖到 workspace 副本上。"""
    target = Path(tempfile.mkdtemp(prefix="b4fin_candidate_"))
    shutil.copytree(PACKAGE_ROOT / "workspace", target, dirs_exist_ok=True)
    if overlay_dir is not None:
        overlay_dir = Path(overlay_dir)
        for src in sorted(overlay_dir.rglob("*")):
            if not src.is_file():
                continue
            rel = src.relative_to(overlay_dir)
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
    return target


def score_candidate(workspace_root: Path, *, db_url: str | None = None) -> dict:
    workspace_root = Path(workspace_root)
    results: dict[str, dict] = {}
    for name in CHECK_SEQUENCE:
        results[name] = checks.run_check(
            name,
            workspace_root=workspace_root,
            src_dir=workspace_root / "src",
            db_url=db_url,
        )
    passed_checks = sum(1 for item in results.values() if item["passed"])
    all_passed = passed_checks == len(CHECK_SEQUENCE)
    return {
        "checks": results,
        "passed_checks": passed_checks,
        "total_checks": len(CHECK_SEQUENCE),
        "score": 100 if all_passed else 0,
        "passed": all_passed,
    }


def score_workspace(*, db_url: str | None = None) -> dict:
    """空提交（未改动 workspace 初始文件）评分。"""
    return score_candidate(PACKAGE_ROOT / "workspace", db_url=db_url)


def score_reference(*, db_url: str | None = None) -> dict:
    """参考解（workspace + reference_solution 覆盖）评分。"""
    candidate = materialize_overlay(PACKAGE_ROOT / "reference_solution")
    try:
        return score_candidate(candidate, db_url=db_url)
    finally:
        shutil.rmtree(candidate, ignore_errors=True)
