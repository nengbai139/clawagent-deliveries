#!/usr/bin/env python3
"""判分入口：对给定提交目录运行判分测试，输出 YES / NO。

用法:
    python3 scoring/judge.py --solution solution/
    python3 scoring/judge.py --solution empty/
退出码: 0 = YES（参考解通过全部判分测试），1 = NO（任一测试失败或超时）。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def resolve_solution(raw: str) -> Path:
    path = Path(raw)
    if path.is_absolute():
        return path
    cwd_candidate = (Path.cwd() / path).resolve()
    if cwd_candidate.exists():
        return cwd_candidate
    return (ROOT / path).resolve()


def sanitize_output(text: str, root: Path) -> str:
    root_str = str(root)
    return text.replace(root_str + os.sep, "").replace(root_str, ".")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="广告投放数据管道 Harbor 任务判分脚本")
    parser.add_argument("--solution", default="solution", help="提交目录（需含 migrate.py / pipeline.py）")
    parser.add_argument("--timeout", type=float, default=120.0, help="pytest 超时秒数")
    args = parser.parse_args(argv)

    solution_dir = resolve_solution(args.solution)
    tests_dir = ROOT / "tests"
    if not tests_dir.is_dir():
        print("NO")
        return 1

    env = os.environ.copy()
    env["SOLUTION_DIR"] = str(solution_dir)
    env["AD_PIPELINE_JUDGE_ACTIVE"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    command = [sys.executable, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"]
    try:
        completed = subprocess.run(
            command,
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=args.timeout,
        )
    except subprocess.TimeoutExpired:
        print("NO")
        return 1
    except OSError:
        print("NO")
        return 1

    output = sanitize_output((completed.stdout or "") + (completed.stderr or ""), ROOT)
    if output.strip():
        print(output.rstrip())

    passed = completed.returncode == 0 and "passed" in output
    print("YES" if passed else "NO")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
