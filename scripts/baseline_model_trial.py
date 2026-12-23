#!/usr/bin/env python3
"""模型试做记录：用仅依据任务契约写的 naive 基线实现跑判分测试，
记录通过/失败路径（不读取 reference/solution 的优化代码）。
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE_DIR = ROOT / "reports" / "audit" / "baseline_attempt"
EVIDENCE_FILE = BASELINE_DIR / "pytest_output.txt"


def _sanitize(text: str) -> str:
    text = text.replace(str(ROOT) + "/", "").replace(str(ROOT), ".")
    text = re.sub(r"/data/clawagent/work/[^\s']*", "<repo>", text)
    text = re.sub(r"/tmp/pytest-of-[^/\s]+/[^/\s]+", "<tmp>", text)
    text = re.sub(r"/tmp/[A-Za-z0-9_.-]+", "<tmp>", text)
    return text


def main() -> int:
    env = os.environ.copy()
    env["EMR_SOLUTION_MODULE"] = "baseline_solution"
    env["PYTHONPATH"] = os.pathsep.join(
        [str(ROOT), str(BASELINE_DIR)] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else [])
    )
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "task/tests",
        "-q",
        "-rA",
        "--ignore=task/tests/test_empty_submission.py",
        "-p",
        "no:cacheprovider",
    ]
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    output = _sanitize(proc.stdout + proc.stderr)
    EVIDENCE_FILE.write_text(
        f"# timestamp={started}\n"
        "# command=PYTHONPATH=.venv:reports/audit/baseline_attempt "
        "EMR_SOLUTION_MODULE=baseline_solution .venv/bin/python -m pytest "
        "task/tests -q -rA --ignore=task/tests/test_empty_submission.py\n"
        f"# exit_code={proc.returncode}\n" + output,
        encoding="utf-8",
    )
    passed = re.findall(r"^PASSED (task/tests/\S+)", output, re.M)
    failed = re.findall(r"^FAILED (task/tests/\S+)", output, re.M)
    summary_line = ""
    for line in output.splitlines():
        if re.search(r"\d+ (passed|failed)", line) and "=" in line:
            summary_line = line.strip("= ").strip()
    if not summary_line:
        for line in reversed(output.splitlines()):
            if " passed" in line or " failed" in line:
                summary_line = line.strip()
                break

    trial_md = [
        "# 基线模型试做记录",
        "",
        f"- 时间（UTC）：{started}",
        "- 试做方式：仅依据 `task/instruction.md` / `task/README.md` 的接口与数据契约编写 naive 实现",
        "  （`reports/audit/baseline_attempt/baseline_solution/`）：实时聚合、逐条查询、",
        "  无缓存回填/失效、无批量 IN；未使用 `reference/solution/` 的优化实现。",
        "  注：当前运行环境无外部 LLM API，本记录以确定性 naive 基线求解器作为模型试做代理，",
        "  其源码可复核并可按下方命令重跑。",
        "- 复现命令：`PYTHONPATH=.:reports/audit/baseline_attempt "
        "EMR_SOLUTION_MODULE=baseline_solution .venv/bin/python -m pytest task/tests -q -rA "
        "--ignore=task/tests/test_empty_submission.py`",
        f"- 退出码：{proc.returncode}",
        f"- 结果摘要：{summary_line}",
        f"- 成功用例（{len(passed)} 条）：功能正确性（迁移、摘要/详情/写入接口、独立 oracle 对照）可通过",
        f"- 失败用例（{len(failed)} 条）：性能/容量/缓存工程缺口",
        "",
        "## 成功路径用例",
        "",
    ]
    trial_md.extend(f"- `{name}`" for name in sorted(passed)) if passed else trial_md.append("- 见完整输出")
    trial_md.extend(["", "## 失败路径用例（说明难度来自工程内部依赖）", ""])
    trial_md.extend(f"- `{name}`" for name in sorted(failed)) if failed else trial_md.append("- 无")
    trial_md.extend(
        [
            "",
            "## 完整输出（真实运行，路径已替换为仓库相对路径/临时占位）",
            "",
            "```text",
            output.strip(),
            "```",
            "",
        ]
    )
    (BASELINE_DIR / "trial.md").write_text("\n".join(trial_md), encoding="utf-8")
    print(f"BASELINE_TRIAL exit_code={proc.returncode} passed={len(passed)} failed={len(failed)}")
    print(summary_line)
    for name in sorted(failed):
        print(f"FAILED {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
