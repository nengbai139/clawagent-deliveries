#!/usr/bin/env python3
"""判分入口：reference 必须全绿，empty（空提交）必须非零退出。"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUBMISSIONS = {
    "reference": "reference.solution",
    "empty": "task.empty_submission",
}


def _sanitize(text: str, cmd: list[str]) -> str:
    text = text.replace(str(ROOT) + "/", "").replace(str(ROOT), ".")
    text = re.sub(r"/data/clawagent/work/[^\s']*", "<repo>", text)
    text = re.sub(r"/tmp/pytest-of-[^/\s]+/[^/\s]+", "<tmp>", text)
    text = re.sub(r"/tmp/[A-Za-z0-9_.-]+", "<tmp>", text)
    command = " ".join(cmd)
    if str(sys.executable) in command:
        command = command.replace(str(sys.executable), ".venv/bin/python")
    return text.replace(" ".join(cmd), command)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--submission", choices=sorted(SUBMISSIONS), default="reference")
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("extra", nargs=argparse.REMAINDER)
    args = parser.parse_args()

    env = os.environ.copy()
    env["EMR_SOLUTION_MODULE"] = SUBMISSIONS[args.submission]
    cmd = [sys.executable, "-m", "pytest", "task/tests", "-q"]
    if args.extra:
        cmd.extend([a for a in args.extra if a != "--"])

    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    output = _sanitize(proc.stdout + proc.stderr, cmd)

    report_path = args.report or (
        ROOT / "reports" / "grading" / f"{args.submission}.txt"
    )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    header = (
        f"# timestamp={started}\n"
        f"# submission={args.submission} module={SUBMISSIONS[args.submission]}\n"
        f"# command=.venv/bin/python -m pytest task/tests -q\n"
        f"# exit_code={proc.returncode}\n"
    )
    report_path.write_text(header + output, encoding="utf-8")
    print(header, end="")
    print(output, end="")
    print(
        f"\nGRADING submission={args.submission} exit_code={proc.returncode} "
        f"report={report_path.relative_to(ROOT)}"
    )
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
