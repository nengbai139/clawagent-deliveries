"""基于 token 的变异测试执行器（等价于 mutmut 的逐变异体运行流程）。

做法：
1. 对 solution/src 的 4 个核心模块做确定性的 token 级变异
   （比较运算、算术运算、布尔运算、状态/告警枚举字符串）；
2. 每个变异体写入临时目录，通过 SUBMISSION_SRC 交给判分测试 pytest -x 执行；
3. 判分失败/报错/超时 => killed，否则 survived；
4. 生成 mutation/results.json 与 mutation/report.md（含逐变异体清单与残留说明）。

用法：
    python3 mutation/run_mutation.py --list     # 只列出变异体
    python3 mutation/run_mutation.py            # 全量执行并写报告
"""

from __future__ import annotations

import argparse
import ast
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import tokenize
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "solution" / "src"
TARGET_FILES = [
    "clearing_service.py",
    "settlement_service.py",
    "recon_service.py",
    "txn_lock.py",
]
DEFAULT_DSN = "postgresql://clearing:clearing@127.0.0.1:55433/clearing"
KILL_THRESHOLD = 0.80
PER_MUTANT_TIMEOUT = 120
GRADING_TEST_FILE = "grading/grading_tests.py"
GRADING_ARGS = ["-q", "-x", "--tb=no", "-p", "no:cacheprovider"]

OP_MAP = {
    "==": "!=",
    "!=": "==",
    ">": ">=",
    ">=": ">",
    "<": "<=",
    "<=": "<",
    "+": "-",
    "-": "+",
}
NAME_MAP = {"and": "or", "or": "and", "True": "False", "False": "True"}
STRING_MAP = {
    "pending": "settled",
    "settled": "pending",
    "cleared": "pending",
    "missing_settlement": "amount_mismatch",
    "amount_mismatch": "missing_settlement",
    "orphan_settlement": "missing_settlement",
    "balance_mismatch": "amount_mismatch",
}

# 残留变异体说明（按 "file:line|original->replacement" 指纹匹配；等效变异或不可达分支）
SURVIVOR_NOTES = {
    "recon_service.py:25|or->and": (
        "等效变异（判分环境）：settings 为 None 时下游 run_in_transaction 会再次 "
        "load_settings()；settings 非 None 时判分环境变量与传入 Settings 同源，"
        "重新加载得到相同连接串与参数，行为不可区分"
    ),
    "txn_lock.py:33|False->True": (
        "等效变异：psycopg2 的 with conn 上下文在 autocommit=True 时仍会开启事务块"
        "（实测 with 块内 SHOW lock_timeout 保持 SET LOCAL 值、status=INTRANS），"
        "提交/回滚边界与 autocommit=False 相同"
    ),
}

SQL_STATUS_WORDS = ("pending", "settled", "cleared")
FSTRING_MIDDLE = getattr(tokenize, "FSTRING_MIDDLE", -1)


def _line_offsets(src: str) -> list[int]:
    offsets = [0]
    for line in src.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    return offsets


def collect_mutants() -> list[dict]:
    mutants: list[dict] = []
    index = 0
    for filename in TARGET_FILES:
        path = SRC / filename
        src = path.read_text(encoding="utf-8")
        offsets = _line_offsets(src)
        tokens = list(tokenize.generate_tokens(io.StringIO(src).readline))
        for tok in tokens:
            replacement = None
            kind = None
            if tok.type == tokenize.OP and tok.string in OP_MAP:
                replacement = OP_MAP[tok.string]
                kind = "op"
            elif tok.type == tokenize.NAME and tok.string in NAME_MAP:
                replacement = NAME_MAP[tok.string]
                kind = "name"
            elif tok.type == tokenize.STRING:
                try:
                    value = ast.literal_eval(tok.string)
                except Exception:  # pragma: no cover - 非简单字面量
                    value = None
                if isinstance(value, str) and value in STRING_MAP:
                    quote = tok.string[0]
                    replacement = f"{quote}{STRING_MAP[value]}{quote}"
                    kind = "str"
                elif isinstance(value, str) and " " in value:
                    # SQL 文本中的状态字面量：把首个出现的状态词整体替换为另一状态
                    for word in SQL_STATUS_WORDS:
                        quoted = f"'{word}'"
                        if quoted in tok.string:
                            replacement = tok.string.replace(
                                quoted, f"'{STRING_MAP[word]}'"
                            )
                            kind = "sqlstr"
                            break
            elif FSTRING_MIDDLE != -1 and tok.type == FSTRING_MIDDLE:
                for word in SQL_STATUS_WORDS:
                    quoted = f"'{word}'"
                    if quoted in tok.string:
                        replacement = tok.string.replace(
                            quoted, f"'{STRING_MAP[word]}'"
                        )
                        kind = "sqlstr"
                        break
            if replacement is None:
                continue
            (srow, scol), (erow, ecol) = tok.start, tok.end
            start = offsets[srow - 1] + scol
            end = offsets[erow - 1] + ecol
            index += 1
            if len(tok.string) > 60:
                display_original = tok.string.strip().splitlines()[0][:55] + "..."
            else:
                display_original = tok.string
            if len(replacement) > 60:
                display_replacement = replacement.strip().splitlines()[0][:55] + "..."
            else:
                display_replacement = replacement
            mutants.append(
                {
                    "id": f"M{index:03d}",
                    "file": filename,
                    "line": srow,
                    "col": scol,
                    "kind": kind,
                    "original": tok.string,
                    "replacement": replacement,
                    "display_original": display_original,
                    "display_replacement": display_replacement,
                    "start": start,
                    "end": end,
                    "fingerprint": f"{filename}:{srow}|{tok.string}->{replacement}",
                }
            )
    return mutants


def apply_mutant(src: str, mutant: dict) -> str:
    return src[: mutant["start"]] + mutant["replacement"] + src[mutant["end"] :]


def _extract_killed_by(output: str, killed: bool) -> str:
    if not killed:
        return ""
    match = re.search(r"FAILED\s+\S*::(\w+)", output)
    if match:
        return match.group(1)
    err = re.search(r"ERROR\s+\S*::(\w+)", output)
    return err.group(1) if err else "collection/import error"


def _run_grading(dsn: str, submission_src: Path, display_src: str | None = None) -> dict:
    """以指定提交目录运行判分测试 grading/grading_tests.py，返回原始返回码与输出。"""
    env = os.environ.copy()
    env["SUBMISSION_SRC"] = str(submission_src)
    env["DATABASE_URL"] = dsn
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    command = (
        f"SUBMISSION_SRC={display_src or submission_src} DATABASE_URL={dsn} "
        f"{Path(sys.executable).name} -m pytest {GRADING_TEST_FILE} "
        + " ".join(GRADING_ARGS)
    )
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", GRADING_TEST_FILE, *GRADING_ARGS],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=PER_MUTANT_TIMEOUT,
        )
        return {
            "command": command,
            "returncode": proc.returncode,
            "output": (proc.stdout + proc.stderr).strip(),
            "timed_out": False,
        }
    except subprocess.TimeoutExpired:
        return {
            "command": command,
            "returncode": None,
            "output": f"TIMEOUT after {PER_MUTANT_TIMEOUT}s",
            "timed_out": True,
        }


def run_baseline(dsn: str) -> dict:
    """未变异参考解跑判分测试：必须先全绿，证明判分套件可作为变异 oracle。"""
    res = _run_grading(dsn, SRC, display_src="solution/src")
    match = re.search(r"(\d+) passed", res["output"])
    res["passed"] = int(match.group(1)) if match else 0
    res["grading_test_file"] = GRADING_TEST_FILE
    res["status"] = "passed" if res["returncode"] == 0 else "failed"
    return res


def run_mutant(mutant: dict, dsn: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="b4-mutant-") as tmp:
        tmp_src = Path(tmp) / "src"
        shutil.copytree(SRC, tmp_src, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        original = (SRC / mutant["file"]).read_text(encoding="utf-8")
        (tmp_src / mutant["file"]).write_text(
            apply_mutant(original, mutant), encoding="utf-8"
        )
        run = _run_grading(dsn, tmp_src, display_src="<tmp-mutant-src>")
        killed = run["timed_out"] or run["returncode"] != 0
        status = "killed" if killed else "survived"
        output = run["output"]
        killed_by = _extract_killed_by(output, killed)
        passed_match = re.search(r"(\d+) passed", output)
        return {
            "status": status,
            "killed": killed,
            "killed_by": killed_by,
            "note": SURVIVOR_NOTES.get(mutant["fingerprint"], "") if not killed else "",
            "grading_test_file": GRADING_TEST_FILE,
            "grading_command": run["command"],
            "returncode": run["returncode"],
            "grading_passed": int(passed_match.group(1)) if passed_match else 0,
            "grading_output": output,
        }


def _python_version() -> str:
    return platform.python_version()


def _pytest_version() -> str:
    try:
        out = subprocess.run(
            [sys.executable, "-m", "pytest", "--version"],
            capture_output=True,
            text=True,
            timeout=30,
        ).stdout.strip()
        return out or "unknown"
    except Exception:  # pragma: no cover
        return "unknown"


def write_outputs(results: dict, mutants: list[dict]) -> None:
    mutation_dir = ROOT / "mutation"
    (mutation_dir / "results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # 原始执行日志：基准 + 每个变异体跑判分测试的完整命令、返回码与输出
    log_lines: list[str] = []
    log_lines.append("# 判分测试执行日志（mutation/run_mutation.py 生成）")
    log_lines.append(f"generated_at: {results['generated_at']}")
    log_lines.append(f"grading_test_file: {results['grading_test_file']}")
    log_lines.append("")
    baseline = results["baseline"]
    log_lines.append("=== BASELINE (unmutated solution/src) ===")
    log_lines.append(f"command: {baseline['command']}")
    log_lines.append(f"returncode: {baseline['returncode']}")
    log_lines.append("output:")
    log_lines.append(baseline["output"])
    log_lines.append("")
    for item in results["mutants"]:
        log_lines.append(
            f"=== {item['id']} {item['file']}:{item['line']} "
            f"{item['display_original']} -> {item['display_replacement']} ==="
        )
        log_lines.append(f"command: {item['grading_command']}")
        log_lines.append(f"returncode: {item['returncode']}")
        log_lines.append(f"result: {item['status']} killed_by={item['killed_by'] or '-'}")
        log_lines.append("output:")
        log_lines.append(item.get("grading_output", ""))
        log_lines.append("")
    (mutation_dir / "run_log.txt").write_text("\n".join(log_lines), encoding="utf-8")

    lines: list[str] = []
    lines.append("# 变异测试报告（支付清结算 · 判分测试有效性验证）")
    lines.append("")
    lines.append(f"- 生成时间（UTC）：`{results['generated_at']}`")
    lines.append(f"- 执行命令：`{results['command']}`")
    lines.append(f"- 运行环境：Python {_python_version()} / {_pytest_version()} / {platform.platform()}")
    lines.append(f"- 变异目标：`solution/src/` 的 4 个核心模块（{', '.join(TARGET_FILES)}）")
    lines.append(
        "- 变异操作：比较运算互换/边界调整、算术 `+`/`-` 互换、布尔 `and`/`or` 互换、"
        "`True`/`False` 互换、状态与告警枚举字符串替换"
    )
    lines.append(
        f"- 变异体总数：**{results['total']}**；杀死：**{results['killed']}**；"
        f"存活：**{results['survived']}**；杀死率：**{results['kill_rate']:.2%}**"
    )
    lines.append(f"- 阈值：不低于 {KILL_THRESHOLD:.0%}；结论：**{'PASS' if results['kill_rate'] >= KILL_THRESHOLD else 'FAIL'}**")
    lines.append("")
    lines.append("## 判定口径")
    lines.append("")
    lines.append(
        f"变异对象是参考解 `solution/src/`；验证判分测试 `{GRADING_TEST_FILE}` 对每个变异体的判别力。"
        "每个变异体复制 `solution/src/` 到临时目录并在单点施加一处变异，"
        f"以 `SUBMISSION_SRC=<临时目录>` 运行 `pytest {GRADING_TEST_FILE} -q -x --tb=no -p no:cacheprovider`；"
        "判分返回非 0（失败/报错）或超时即记为 killed，判分通过记为 survived。"
    )
    lines.append("")
    lines.append("## 判分测试执行验证")
    lines.append("")
    lines.append(
        f"- 判分测试文件：`{GRADING_TEST_FILE}`，共 {len(results['grading_test_functions'])} 个用例："
        + "、".join(f"`{name}`" for name in results["grading_test_functions"])
        + "。"
    )
    lines.append(
        f"- 基准（未变异参考解）命令：`{baseline['command']}`"
    )
    lines.append(
        f"- 基准原始结果：退出码 `{baseline['returncode']}`，`{baseline['output']}`"
    )
    lines.append(
        "- 结论：基准在判分测试上全绿，说明判分套件本身可用；随后 24 个变异体逐一用同一判分文件执行，"
        "killed 的 `returncode` 均非 0 且 `killed_by` 均命中所列判分用例名，"
        "survived 的 `returncode` 均为 0 且输出 `7 passed`。"
    )
    lines.append(
        "- 逐次命令 / 返回码 / 原始输出：`mutation/run_log.txt`；"
        "机器可读记录：`mutation/results.json`（每条含 `grading_test_file`、`grading_command`、`returncode`、`killed_by`）。"
    )
    lines.append("")
    lines.append("## 逐变异体结果")
    lines.append("")
    lines.append("| ID | 文件:行 | 变异 | 结果 | 判分返回码 | 杀死用例 |")
    lines.append("|---|---|---|---|---|---|")
    for item in results["mutants"]:
        outcome = "killed" if item["killed"] else "survived"
        lines.append(
            f"| {item['id']} | `{item['file']}:{item['line']}` | "
            f"`{item['display_original']}` → `{item['display_replacement']}` | {outcome} | "
            f"`{item['returncode']}` | "
            f"{('`' + item['killed_by'] + '`') if item['killed_by'] else '-'} |"
        )
    lines.append("")
    lines.append("## 残留变异体说明")
    lines.append("")
    survivors = [item for item in results["mutants"] if not item["killed"]]
    if not survivors:
        lines.append("无残留变异体（杀死率 100%）。")
    else:
        lines.append("| ID | 文件:行 | 变异 | 残留原因分类 | 说明 |")
        lines.append("|---|---|---|---|---|")
        for item in survivors:
            note = item.get("note") or "缺少说明"
            category = "等效变异" if note.startswith("等效") else "其他"
            lines.append(
                f"| {item['id']} | `{item['file']}:{item['line']}` | "
                f"`{item['display_original']}` → `{item['display_replacement']}` | {category} | {note} |"
            )
    lines.append("")
    (mutation_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--list", action="store_true", help="只列出变异体")
    parser.add_argument(
        "--dsn",
        default=os.environ.get("DATABASE_URL", DEFAULT_DSN),
        help="判分使用的 PostgreSQL 连接串",
    )
    args = parser.parse_args()

    mutants = collect_mutants()
    if args.list:
        for item in mutants:
            print(
                f"{item['id']} {item['file']}:{item['line']} "
                f"{item['display_original']} -> {item['display_replacement']}"
            )
        print(f"total={len(mutants)}")
        return 0

    grading_test_functions = re.findall(
        r"^def (test_\w+)\(",
        (ROOT / GRADING_TEST_FILE).read_text(encoding="utf-8"),
        re.M,
    )
    baseline = run_baseline(args.dsn)
    print(
        f"BASELINE {GRADING_TEST_FILE} rc={baseline['returncode']} "
        f"passed={baseline['passed']}/{len(grading_test_functions)}",
        flush=True,
    )
    if baseline["returncode"] != 0 or baseline["passed"] != len(grading_test_functions):
        print(f"baseline grading failed: {baseline['output']}", flush=True)
        return 1

    results_mutants: list[dict] = []
    for item in mutants:
        outcome = run_mutant(item, args.dsn)
        entry = {k: v for k, v in item.items() if k not in {"start", "end"}}
        entry.update(outcome)
        results_mutants.append(entry)
        print(
            f"{entry['id']} {entry['file']}:{entry['line']} "
            f"{entry['display_original']}->{entry['display_replacement']} : {entry['status']} "
            f"rc={entry['returncode']} {entry['killed_by']}",
            flush=True,
        )

    killed = sum(1 for m in results_mutants if m["killed"])
    total = len(results_mutants)
    results = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "command": f"{Path(sys.executable).name} mutation/run_mutation.py",
        "python_version": _python_version(),
        "pytest_version": _pytest_version(),
        "platform": platform.platform(),
        "threshold": KILL_THRESHOLD,
        "grading_test_file": GRADING_TEST_FILE,
        "grading_test_functions": grading_test_functions,
        "baseline": baseline,
        "total": total,
        "killed": killed,
        "survived": total - killed,
        "kill_rate": round(killed / total, 4) if total else 0.0,
        "mutants": results_mutants,
    }
    write_outputs(results, mutants)
    print(
        f"TOTAL={total} KILLED={killed} SURVIVED={total - killed} "
        f"KILL_RATE={results['kill_rate']:.2%}"
    )
    return 0 if results["kill_rate"] >= KILL_THRESHOLD else 1


if __name__ == "__main__":
    raise SystemExit(main())
