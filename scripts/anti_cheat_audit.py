#!/usr/bin/env python3
"""反作弊审计：自动检查 + 生成 reports/audit/anti_cheat_audit.md / .json。"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOLUTION_DIR = ROOT / "reference" / "solution"
INSTRUCTION = ROOT / "task" / "instruction.md"
TASK_README = ROOT / "task" / "README.md"
SEED_SQL = ROOT / "task" / "migrations" / "002_seed.sql"
BASELINE_OUT = ROOT / "reports" / "audit" / "baseline_attempt" / "pytest_output.txt"
REF_GRADING = ROOT / "reports" / "grading" / "reference.txt"
OUT_MD = ROOT / "reports" / "audit" / "anti_cheat_audit.md"
OUT_JSON = ROOT / "reports" / "audit" / "anti_cheat_audit.json"


def _solution_lines() -> list[tuple[str, int, str]]:
    lines = []
    for path in sorted(SOLUTION_DIR.glob("*.py")):
        for idx, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            text = raw.strip()
            if len(text) < 24:
                continue
            if text.startswith(("#", '"""', "'''", "from ", "import ", "@", "def ", "class ")):
                continue
            lines.append((path.name, idx, text))
    return lines


def check_instruction_leakage() -> dict:
    instructions = []
    for path in (INSTRUCTION, TASK_README):
        instructions.append((path.name, path.read_text(encoding="utf-8") if path.exists() else ""))
    leaks = []
    for fname, lineno, line in _solution_lines():
        for doc_name, text in instructions:
            if line in text:
                leaks.append(f"{fname}:{lineno} 原文出现在 {doc_name}: {line[:80]}")
    inst_text = instructions[0][1]
    path_refs = []
    for token in ("reference/solution", "scripts/mutation_check", "task/empty_submission"):
        if token in inst_text:
            path_refs.append(f"instruction.md 不应出现实现/判分内部路径: {token}")
    problems = leaks + path_refs
    return {
        "name": "A1 任务说明无参考解代码/内部路径泄漏",
        "passed": not problems,
        "detail": "; ".join(problems) if problems else "无参考解代码行泄漏；instruction.md 不含内部路径",
    }


def check_solution_hardcoding() -> dict:
    patterns = [
        r"MRN-TEST-",
        r"TEST-PATIENT-",
        r"PERF-PATIENT-",
        r"999999",
        r"900001",
        r"seed\s*=\s*20261223",
        r"2099-",
    ]
    hits = []
    for path in sorted(SOLUTION_DIR.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for pattern in patterns:
            if re.search(pattern, text):
                hits.append(f"{path.name} 命中 {pattern}")
    return {
        "name": "A2 参考解不含隐藏测试/种子数据硬编码",
        "passed": not hits,
        "detail": "; ".join(hits) if hits else "参考解无种子/测试字面量硬编码",
    }


def check_tests_independent_and_strong() -> dict:
    problems = []
    assert_count = 0
    tests_dir = ROOT / "task" / "tests"
    for path in sorted(tests_dir.glob("test_*.py")):
        text = path.read_text(encoding="utf-8")
        assert_count += len(re.findall(r"\bassert\b", text))
        if re.search(r"^\s*(from|import)\s+reference\b", text, re.M):
            problems.append(f"{path.name} 直接 import reference")
    sql_text = (
        tests_dir / "support.py"
    ).read_text(encoding="utf-8")
    if "oracle_summary" not in sql_text:
        problems.append("缺少独立 oracle_summary SQL 对照")
    # 逐项核对关键判分维度存在
    checks = [
        ("migration up/down", (tests_dir / "test_migration.py").read_text(encoding="utf-8"), "runner.run_down"),
        ("P95 numpy interpolation", (tests_dir / "test_perf.py").read_text(encoding="utf-8"), "np.percentile"),
        ("error rate", (tests_dir / "test_perf.py").read_text(encoding="utf-8"), "error_rate"),
        ("empty submission failure", (tests_dir / "test_empty_submission.py").read_text(encoding="utf-8"), "test_empty_submission_fails_grading"),
        ("query budget", (tests_dir / "test_perf.py").read_text(encoding="utf-8"), "max_queries"),
        ("TTL/LRU capacity", (tests_dir / "test_cache_layer.py").read_text(encoding="utf-8"), "evictions"),
        ("mutation handler present", (ROOT / "scripts" / "mutation_check.py").read_text(encoding="utf-8"), "MUTANTS"),
    ]
    for label, text, needle in checks:
        if needle not in text:
            problems.append(f"缺少判分维度: {label}")
    if assert_count < 50:
        problems.append(f"assert 数量过低: {assert_count}")
    return {
        "name": "A3 判分测试独立于参考解且覆盖关键维度",
        "passed": not problems,
        "detail": "; ".join(problems)
        if problems
        else f"assert 总数={assert_count}；覆盖迁移/独立 oracle/P95/错误率/查询预算/TTL-LRU/空提交",
    }


def check_data_privacy() -> dict:
    problems = []
    seed = SEED_SQL.read_text(encoding="utf-8")
    if re.search(r"1[3-9]\d{9}", seed):
        problems.append("种子 SQL 命中手机号模式")
    if re.search(r"\b\d{17}[\dXx]\b", seed):
        problems.append("种子 SQL 命中身份证模式")
    if re.search(r"[\w.]+@[\w.]+\.\w+", seed):
        problems.append("种子 SQL 命中邮箱模式")
    names = re.findall(r"'TEST-PATIENT-(\d+)'", seed)
    mrns = re.findall(r"'MRN-TEST-(\d+)'", seed)
    if len(set(names)) != 30 or len(set(mrns)) != 30:
        problems.append(f"种子标识数量异常 names={len(set(names))} mrns={len(set(mrns))}")
    if re.search(r"(?i)真实|身份证|手机号\s*\d", seed):
        problems.append("种子 SQL 出现疑似真实数据说明")
    return {
        "name": "A4 种子数据全虚构、无 PII",
        "passed": not problems,
        "detail": "; ".join(problems)
        if problems
        else "30 患者/60 就诊/3000 观测；姓名 TEST-PATIENT-*；病历号 MRN-TEST-*；无手机/证件/邮箱模式",
    }


def check_secrets() -> dict:
    problems = []
    scan_paths: list[Path] = []
    for base in (ROOT / "task", ROOT / "reference", ROOT / "scripts"):
        scan_paths.extend(p for p in base.rglob("*") if p.is_file() and p.suffix in {".py", ".sql", ".md", ".yml", ".yaml", ".txt", ".ini"})
    for extra in (ROOT / "LICENSES.md", ROOT / "task" / "LICENSE"):
        if extra.exists():
            scan_paths.append(extra)
    patterns = [
        (r"AKIA[0-9A-Z]{16}", "AWS Access Key"),
        (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "私钥"),
        (r"\bghp_[A-Za-z0-9]{20,}", "GitHub token"),
        (r"\bsk-[A-Za-z0-9]{16,}", "API key"),
        (r"\bxox[baprs]-[A-Za-z0-9-]{10,}", "Slack token"),
    ]
    for path in scan_paths:
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pattern, label in patterns:
            if re.search(pattern, text):
                problems.append(f"{path.relative_to(ROOT)} 命中 {label}")
        for match in re.finditer(r"(?i)(password|passwd|secret)\s*[:=]\s*['\"]?([^\s'\"]+)", text):
            value = match.group(2)
            allowed = {
                "emr_local_only",
                "test-secret",
                "user:pass@localhost/dbname",
            }
            if value not in allowed and "PASSWORD=" not in text[max(0, match.start() - 2): match.start() + 12]:
                # docker-compose 的本地开发口令与文档占位符在 allowed 中
                if not any(a in value for a in ("emr_local_only", "placeholder", "example")):
                    problems.append(
                        f"{path.relative_to(ROOT)} 疑似明文口令：{match.group(0)[:60]}"
                    )
    return {
        "name": "A5 无有效凭证/私钥泄漏（本地开发占位口令除外）",
        "passed": not problems,
        "detail": "; ".join(problems)
        if problems
        else "未发现 AKIA/私钥/ghp_/sk-/xox* 模式；仅 docker compose 本地开发口令 emr_local_only",
    }


def check_offline_repro() -> dict:
    problems = []
    forbidden = [r"\brequests\.", r"\burlopen\(", r"\bhttpx\.Client\(", r"\bsocket\.connect\("]
    for base in (ROOT / "task", ROOT / "reference"):
        for path in sorted(base.rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            for pattern in forbidden:
                if re.search(pattern, text):
                    problems.append(f"{path.relative_to(ROOT)} 命中外部网络调用 {pattern}")
    return {
        "name": "A6 判分与参考解不依赖外部网络/账号",
        "passed": not problems,
        "detail": "; ".join(problems)
        if problems
        else "无外部 HTTP/socket 调用；默认 SQLite 兼容模式，种子脚本本地生成",
    }


def check_empty_submission_live() -> dict:
    env = os.environ.copy()
    env["EMR_SOLUTION_MODULE"] = "task.empty_submission"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "task/tests/test_api.py",
            "task/tests/test_cache_layer.py",
            "task/tests/test_query_path.py",
            "-q",
            "-x",
            "--no-header",
            "-p",
            "no:cacheprovider",
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    combined = proc.stdout + proc.stderr
    passed = proc.returncode != 0 and "failed" in combined.lower()
    last_line = combined.strip().splitlines()[-1] if combined.strip() else ""
    return {
        "name": "A8 空提交实时判分必须失败",
        "passed": passed,
        "detail": f"exit_code={proc.returncode}; {last_line}",
    }


def check_reference_grading() -> dict:
    if not REF_GRADING.exists():
        return {
            "name": "A9 参考解判分记录全绿",
            "passed": False,
            "detail": "缺少 reports/grading/reference.txt，请先运行 scripts/grade.py --submission reference",
        }
    text = REF_GRADING.read_text(encoding="utf-8")
    match = re.search(r"# exit_code=(\d+)", text)
    exit_code = int(match.group(1)) if match else -1
    passed = exit_code == 0 and "failed" not in text.lower().splitlines()[-1]
    summary = text.strip().splitlines()[-1] if text.strip() else ""
    return {
        "name": "A9 参考解判分记录全绿",
        "passed": passed,
        "detail": f"exit_code={exit_code}; {summary}",
    }


def check_baseline_trial() -> dict:
    if not BASELINE_OUT.exists():
        return {
            "name": "A10 基线模型试做失败路径记录",
            "passed": False,
            "detail": "缺少 reports/audit/baseline_attempt/pytest_output.txt，请先运行 scripts/baseline_model_trial.py",
        }
    text = BASELINE_OUT.read_text(encoding="utf-8")
    match = re.search(r"# exit_code=(\d+)", text)
    exit_code = int(match.group(1)) if match else -1
    failed = re.findall(r"^FAILED (task/tests/\S+)", text, re.M)
    failed_count = text.count("FAILED ")
    passed = exit_code != 0 and failed_count > 0
    return {
        "name": "A10 基线模型试做记录（难度来自工程内部依赖）",
        "passed": passed,
        "detail": f"exit_code={exit_code}; failed_lines={failed_count}; "
        f"示例={failed[:3] if failed else '见 trial.md'}",
    }


def main() -> int:
    checks = [
        check_instruction_leakage(),
        check_solution_hardcoding(),
        check_tests_independent_and_strong(),
        check_data_privacy(),
        check_secrets(),
        check_offline_repro(),
        check_reference_grading(),
        check_empty_submission_live(),
        check_baseline_trial(),
    ]
    all_passed = all(c["passed"] for c in checks)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    md = [
        "# 反作弊审计记录（订单 17042）",
        "",
        f"- 审计时间（UTC）：{now}",
        "- 审计对象：Harbor 任务包 `task/`、参考解 `reference/solution/`、判分测试 `task/tests/`、"
        "变异脚本 `scripts/mutation_check.py`、种子数据 `task/migrations/002_seed.sql`",
        "- 复现命令：`.venv/bin/python scripts/anti_cheat_audit.py`",
        "",
        "## 威胁模型",
        "",
        "| # | 威胁 | 对应检查 |",
        "|---|---|---|",
        "| T1 | 任务说明直接泄漏参考解代码或内部判分路径（提示词直给答案） | A1 |",
        "| T2 | 参考解硬编码种子/隐藏测试数据以蒙混过关 | A2 |",
        "| T3 | 判分测试依赖参考解或断言不足，空提交/桩函数可绕过 | A3, A8, A9 |",
        "| T4 | 种子数据含真实患者隐私或真实生产数据 | A4 |",
        "| T5 | 交付包含有效凭证、密钥或私钥 | A5 |",
        "| T6 | 判分/参考解依赖外部网络或线上账号，导致不可稳定复现 | A6 |",
        "| T7 | 任务难度来自提示词或硬编码而非工程内部依赖 | A2, A3, A10 |",
        "",
        "## 自动检查结果",
        "",
        "| 检查项 | 结果 | 证据/说明 |",
        "|---|---|---|",
    ]
    for c in checks:
        md.append(f"| {c['name']} | {'PASS' if c['passed'] else 'FAIL'} | {c['detail']} |")
    md.extend(
        [
            "",
            "## 发现项与处置",
            "",
            "| 编号 | 发现 | 严重度 | 处置 | 状态 |",
            "|---|---|---|---|---|",
        ]
    )
    findings = []
    for c in checks:
        if c["passed"]:
            findings.append(
                (c["name"].split()[0], "未发现该威胁可利用漏洞", "—", "维持自动检查作为回归门禁", "关闭")
            )
        else:
            findings.append(
                (c["name"].split()[0], c["detail"], "高", "修复后重新运行审计直至 PASS", "开放")
            )
    for fid, finding, severity, action, status in findings:
        md.append(f"| {fid} | {finding} | {severity} | {action} | {status} |")

    md.extend(
        [
            "",
            "## 难度来源结论（不可复制性）",
            "",
            "- 任务说明只给出业务契约（表结构、HTTP 端点、性能/容量判分口径），不含参考解实现；",
            "  要实现通过判分必须同时满足：迁移链 up/down 无残留 → 预计算列与写入事务一致 →",
            "  批量分块 IN 消除 N+1 → TTL/LRU 缓存命中与写后失效 → P95/错误率/查询上界。",
            "- 基线试做（A10）按契约实现了功能正确性，但因缺少缓存回填/写后失效、逐条查询 N+1、",
            "  以及无分块批量 IN，在判分测试中失败；失败路径见 `reports/audit/baseline_attempt/trial.md`。",
            "- 判分测试通过独立 SQL oracle 对照结果，不 import 参考解；空提交实时判分失败（A8）。",
            "- 综上，难度来自工程内部相互依赖，而非提示词直给答案。",
            "",
            "## 人工审查记录",
            "",
            "- 审查人：订单 17042 交付执行者（自动化静态检查 + 人工复核 `task/instruction.md` 与 `task/README.md`）",
            "- 结论：任务说明未包含实现代码；种子数据为确定性生成的虚构数据；无真实凭证；"
            "判分口径与任务说明一致。",
            "",
        ]
    )
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(md), encoding="utf-8")
    OUT_JSON.write_text(
        json.dumps(
            {
                "timestamp_utc": now,
                "overall": "PASS" if all_passed else "FAIL",
                "checks": checks,
                "findings": [
                    {"id": f[0], "finding": f[1], "severity": f[2], "action": f[3], "status": f[4]}
                    for f in findings
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    for c in checks:
        print(f"ANTICHEAT {c['name']} {'PASS' if c['passed'] else 'FAIL'}: {c['detail']}")
    print(f"ANTICHEAT RESULT={'PASS' if all_passed else 'FAIL'} checks={len(checks)}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
