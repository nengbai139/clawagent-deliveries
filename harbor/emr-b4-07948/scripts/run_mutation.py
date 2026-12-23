"""变异测试：对 tests/test_grader.py 源码注入 12 个文本/Python 变异体，
在参考解恢复后的同一数据库上逐个运行，输出杀死/存活与杀灭率到
tests/mutation_report.md。"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import config
import db
import prepare_task
import reference_solution

TEST_REL = "tests/test_grader.py"

MUTANTS: list[dict[str, str]] = [
    {
        "id": "M01",
        "operator": "边界值",
        "description": "患者总数断言 13 改为 12",
        "old": 'assert _scalar("SELECT count(*) FROM patients") == 13',
        "new": 'assert _scalar("SELECT count(*) FROM patients") == 12',
    },
    {
        "id": "M02",
        "operator": "断言取反",
        "description": "病历号确定性映射断言 == 改为 !=",
        "old": "assert mapping == EXPECTED_MRNS",
        "new": "assert mapping != EXPECTED_MRNS",
    },
    {
        "id": "M03",
        "operator": "常量替换",
        "description": "修复日志中 id=7 的原病历号 MRN-0002 改为 MRN-0007",
        "old": 'assert details[7] == "MRN-0002 -> MRN-DUP-7"',
        "new": 'assert details[7] == "MRN-0007 -> MRN-DUP-7"',
    },
    {
        "id": "M04",
        "operator": "边界值",
        "description": "隔离 encounters 期望 id 列表 [101, 102] 截断为 [101]",
        "old": "assert [int(r[0]) for r in rows] == [101, 102]",
        "new": "assert [int(r[0]) for r in rows] == [101]",
    },
    {
        "id": "M05",
        "operator": "边界值",
        "description": "隔离 diagnoses 期望 id 列表 [201, 202] 截断为 [201]",
        "old": "assert [int(r[0]) for r in rows] == [201, 202]",
        "new": "assert [int(r[0]) for r in rows] == [201]",
    },
    {
        "id": "M06",
        "operator": "边界值",
        "description": "隔离 prescriptions 期望 id 列表 [301, 302, 303] 截断为前两项",
        "old": "assert [int(r[0]) for r in rows] == [301, 302, 303]",
        "new": "assert [int(r[0]) for r in rows] == [301, 302]",
    },
    {
        "id": "M07",
        "operator": "断言取反",
        "description": "约束集合断言 == 改为 !=",
        "old": "assert set(flags) == EXPECTED_CONSTRAINTS",
        "new": "assert set(flags) != EXPECTED_CONSTRAINTS",
    },
    {
        "id": "M08",
        "operator": "断言取反",
        "description": "陈旧会话为空断言 == [] 改为 != []",
        "old": "assert sessions == []",
        "new": "assert sessions != []",
    },
    {
        "id": "M09",
        "operator": "常量替换",
        "description": "encounter 3 期望状态 discharged 改为 open",
        "old": 'assert enc == [("呼吸内科", "discharged")]',
        "new": 'assert enc == [("呼吸内科", "open")]',
    },
    {
        "id": "M10",
        "operator": "边界值",
        "description": "隔离修复日志条数断言 7 改为 6",
        "old": "assert _scalar(\"SELECT count(*) FROM emr_repair_log WHERE action = 'quarantine_orphan'\") == 7",
        "new": "assert _scalar(\"SELECT count(*) FROM emr_repair_log WHERE action = 'quarantine_orphan'\") == 6",
    },
    {
        "id": "M11",
        "operator": "边界值",
        "description": "encounters 总数守恒 16+2==18 改为 ==19",
        "old": "assert enc_base + enc_q == 18",
        "new": "assert enc_base + enc_q == 19",
    },
    {
        "id": "M12",
        "operator": "断言弱化（等价变异）",
        "description": "约束已校验断言 all(flags.values()) 后追加 or True",
        "old": "assert all(flags.values())",
        "new": "assert all(flags.values()) or True",
    },
]


def _line_of(source: str, needle: str) -> int:
    return source[: source.index(needle)].count("\n") + 1


def run_mutant(
    mutant: dict[str, str],
    source: str,
    *,
    dsn: str,
    work_dir: Path,
) -> dict[str, object]:
    count = source.count(mutant["old"])
    if count != 1:
        return {
            "id": mutant["id"],
            "error": f"pattern matched {count} times (expected 1)",
            "status": "error",
        }
    mutated = source.replace(mutant["old"], mutant["new"], 1)
    line = _line_of(source, mutant["old"])
    mutant_dir = work_dir / mutant["id"]
    mutant_dir.mkdir(parents=True, exist_ok=True)
    mutant_file = mutant_dir / "test_grader_mutant.py"
    mutant_file.write_text(mutated, encoding="utf-8")

    env = dict(os.environ)
    env["EMR_PG_DSN"] = dsn
    env["EMR_HARBOR_ROOT"] = str(config.HARBOR_ROOT)
    env["EMR_SKIP_READY_WAIT"] = "1"
    started = time.time()
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(mutant_file),
            "-q",
            "--tb=no",
            "-p",
            "no:cacheprovider",
        ],
        cwd=config.HARBOR_ROOT,
        env=env,
        text=True,
        capture_output=True,
    )
    elapsed = round(time.time() - started, 3)
    summary_line = ""
    combined = (proc.stdout + "\n" + proc.stderr).strip().splitlines()
    for line_text in reversed(combined):
        if "failed" in line_text or "passed" in line_text or "error" in line_text:
            summary_line = line_text.strip()
            break
    return {
        "id": mutant["id"],
        "operator": mutant["operator"],
        "description": mutant["description"],
        "location": f"{TEST_REL}:{line}",
        "old": mutant["old"],
        "new": mutant["new"],
        "returncode": proc.returncode,
        "status": "killed" if proc.returncode != 0 else "survived",
        "summary_line": summary_line,
        "elapsed_seconds": elapsed,
    }


def format_report(results: list[dict[str, object]], dsn_kind: str) -> str:
    killed = sum(1 for r in results if r["status"] == "killed")
    survived = sum(1 for r in results if r["status"] == "survived")
    errors = sum(1 for r in results if r["status"] == "error")
    scored = killed + survived
    rate = (killed / scored * 100.0) if scored else 0.0
    lines = [
        "# 变异测试报告（tests/test_grader.py）",
        "",
        "- 被测对象：`tests/test_grader.py`（判分测试源码），基准状态：参考解恢复后的 EMR 数据库。",
        f"- 变异体数量：{len(results)}（目标 ≥ 8）；杀死 {killed}，存活 {survived}，工具错误 {errors}。",
        f"- 杀灭率：{killed}/{scored} = **{rate:.2f}%**（要求 ≥ 80% 且 < 100%）。",
        f"- 判分数据库：{dsn_kind}",
        "- 复跑命令：`python scripts/run_mutation.py`（重建故障现场并执行参考解后逐个运行变异体）。",
        "",
        "| ID | 变异算子 | 注入位置 | 变异体描述 | 结果 | 判分输出摘要 |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        if r["status"] == "error":
            lines.append(
                f"| {r['id']} | - | - | {r.get('error', '')} | error | - |"
            )
            continue
        desc = str(r["description"]).replace("|", "\\|")
        summary = str(r["summary_line"]).replace("|", "\\|")
        lines.append(
            f"| {r['id']} | {r['operator']} | `{r['location']}` | {desc} | "
            f"**{r['status']}** | `{summary}` |"
        )
    lines += [
        "",
        "## 存活变异体说明",
        "",
        "- M12（`assert all(flags.values())` → `assert all(flags.values()) or True`）是断言弱化型等价变异：",
        "  在参考解恢复后的数据库上，`convalidated` 本应全为 true，`or True` 不会改变通过/失败结果；",
        "  它暴露的是“判分测试无法区分约束是否真正 validated”的覆盖盲区（要杀死它需要额外构造",
        "  一个 `convalidated=false` 的 `NOT VALID` 外键状态用例，本任务环境未注入该状态）。",
        "- 按验收约束“杀灭率 ≥ 80% 且低于 100%”，保留该真实存活的变异体，不做人为排除。",
        "",
        "## 复跑输出（节选）",
        "",
        "```text",
    ]
    for r in results:
        if r["status"] == "error":
            lines.append(f"{r['id']}: ERROR {r.get('error')}")
        else:
            lines.append(
                f"{r['id']} {r['status']:<8} rc={r['returncode']} {r['summary_line']}"
            )
    lines += ["```", ""]
    return "\n".join(lines)


def run(dsn: str | None = None) -> dict[str, object]:
    target = dsn or db.get_dsn()
    config.PG_DATA_DIR.mkdir(parents=True, exist_ok=True)
    prepare_task.prepare(target, spawn_lock_holder=True)
    reference_solution.solve(target)
    source = (config.HARBOR_ROOT / TEST_REL).read_text(encoding="utf-8")
    work_dir = Path(tempfile.mkdtemp(prefix="mutants-", dir=config.PG_DATA_DIR))
    results: list[dict[str, object]] = []
    try:
        for mutant in MUTANTS:
            results.append(run_mutant(mutant, source, dsn=target, work_dir=work_dir))
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
    killed = sum(1 for r in results if r["status"] == "killed")
    survived = sum(1 for r in results if r["status"] == "survived")
    scored = killed + survived
    rate = (killed / scored * 100.0) if scored else 0.0
    report = format_report(results, "本地托管 PostgreSQL 集群" if not config.EXPLICIT_DSN else "EMR_PG_DSN")
    report_path = config.HARBOR_ROOT / "tests" / "mutation_report.md"
    report_path.write_text(report, encoding="utf-8")
    return {
        "mutants": len(results),
        "killed": killed,
        "survived": survived,
        "kill_rate_percent": round(rate, 2),
        "results": results,
        "report_path": str(report_path.relative_to(config.HARBOR_ROOT)),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="运行判分测试变异测试")
    parser.add_argument("--dsn", default=None)
    args = parser.parse_args()
    summary = run(args.dsn)
    print(
        f"mutants={summary['mutants']} killed={summary['killed']} "
        f"survived={summary['survived']} kill_rate={summary['kill_rate_percent']:.2f}%"
    )
    for r in summary["results"]:
        if r["status"] == "error":
            print(f"  {r['id']} ERROR {r.get('error')}")
        else:
            print(f"  {r['id']} {r['status']:<8} {r['summary_line']}")
    print("report:", summary["report_path"])
    ok = (
        summary["mutants"] >= 8
        and 80.0 <= summary["kill_rate_percent"] < 100.0
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
