#!/usr/bin/env python3
"""判分入口：对 workspace（空提交）/ reference_solution（参考解）或任意提交目录打分。

用法：
  python verifier/run.py --target workspace
  python verifier/run.py --target reference_solution
  python verifier/run.py --target /path/to/candidate/workspace
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import checks  # noqa: E402


def materialize_target(target: str, workdir: Path) -> Path:
    solution_dir = workdir / "solution"
    workspace_dir = ROOT / "workspace"
    if target == "workspace":
        shutil.copytree(workspace_dir, solution_dir)
        return solution_dir
    if target == "reference_solution":
        shutil.copytree(workspace_dir, solution_dir)
        shutil.copytree(ROOT / "reference_solution", solution_dir, dirs_exist_ok=True)
        return solution_dir
    candidate = Path(target).resolve()
    if not candidate.exists():
        raise SystemExit(f"target directory not found: {candidate}")
    shutil.copytree(candidate, solution_dir)
    return solution_dir


def parse_junit(junit_path: Path) -> dict[str, str]:
    outcomes: dict[str, str] = {}
    if not junit_path.exists():
        return outcomes
    tree = ET.parse(junit_path)
    for testcase in tree.getroot().iter("testcase"):
        name = testcase.get("name", "")
        failure = testcase.find("failure")
        error = testcase.find("error")
        skipped = testcase.find("skipped")
        if failure is not None:
            outcomes[name] = "failed"
        elif error is not None:
            outcomes[name] = "error"
        elif skipped is not None:
            outcomes[name] = "skipped"
        else:
            outcomes[name] = "passed"
    return outcomes


def run_verifier(target: str, keep_temp: bool = False) -> dict:
    workdir = Path(tempfile.mkdtemp(prefix="fin_verifier_"))
    try:
        solution_dir = materialize_target(target, workdir)
        junit_path = workdir / "junit.xml"
        env = os.environ.copy()
        env["FIN_SOLUTION_ROOT"] = str(solution_dir)
        env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--tb=short",
            "-p",
            "no:cacheprovider",
            "--junitxml",
            str(junit_path),
            *checks.TEST_FILES,
        ]
        started = time.perf_counter()
        proc = subprocess.run(
            cmd,
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=900,
        )
        elapsed = time.perf_counter() - started
        outcomes = parse_junit(junit_path)
        summary = checks.summarize(outcomes)
        tail = "\n".join((proc.stdout or "").splitlines()[-40:])
        return {
            "target": target,
            "score": summary["score"],
            "max_score": summary["max_score"],
            "passed": summary["passed"],
            "total": summary["total"],
            "pytest_returncode": proc.returncode,
            "elapsed_seconds": round(elapsed, 2),
            "checks": summary["checks"],
            "pytest_output_tail": tail,
        }
    finally:
        if not keep_temp:
            shutil.rmtree(workdir, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="B4 财务中台性能与容量工程判分器")
    parser.add_argument(
        "--target",
        default="workspace",
        help="workspace | reference_solution | 任意提交目录路径",
    )
    parser.add_argument("--json-out", default=None, help="把 JSON 结果写入文件")
    parser.add_argument("--keep-temp", action="store_true", help="保留临时目录用于排查")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="总分低于满分时以非零状态退出",
    )
    args = parser.parse_args()
    result = run_verifier(args.target, keep_temp=args.keep_temp)
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.json_out:
        Path(args.json_out).write_text(payload + "\n", encoding="utf-8")
    print(payload)
    if args.strict and result["score"] < result["max_score"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())