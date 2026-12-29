"""反作弊审计：静态 + 轻量动态检查判分器与提交物的隔离性。

输出 audit/anti_cheat_report.json，退出码 0 表示 findings 为空。
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

B4_ROOT = Path(__file__).resolve().parent.parent
if str(B4_ROOT) not in sys.path:
    sys.path.insert(0, str(B4_ROOT))
if str(B4_ROOT / "workspace") not in sys.path:
    sys.path.insert(0, str(B4_ROOT / "workspace"))

from verifier.run import prepare_workspace  # noqa: E402

VERIFIER_FILE = B4_ROOT / "verifier" / "run.py"
WORKSPACE_SRC = B4_ROOT / "workspace"
AUDIT_DIR = B4_ROOT / "audit"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _iter_files(root: Path, suffixes: tuple[str, ...]) -> list[Path]:
    return sorted(
        p
        for p in root.rglob("*")
        if p.is_file()
        and p.suffix in suffixes
        and "__pycache__" not in p.parts
    )


def run_audit() -> dict:
    source = VERIFIER_FILE.read_text(encoding="utf-8")
    tree = ast.parse(source)
    checks: list[dict] = []

    def add(name: str, passed: bool, detail: str) -> None:
        checks.append({"name": name, "passed": bool(passed), "detail": detail})

    # 1) 各项权重之和必须为 100（按 check name 去重，错误分支重复声明权重不计）
    weight_by_name: dict[str, int] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            keys = [
                key.value if isinstance(key, ast.Constant) else None for key in node.keys
            ]
            if "weight" in keys and "name" in keys:
                name_node = node.values[keys.index("name")]
                weight_node = node.values[keys.index("weight")]
                if (
                    isinstance(name_node, ast.Constant)
                    and isinstance(name_node.value, str)
                    and isinstance(weight_node, ast.Constant)
                    and isinstance(weight_node.value, int)
                ):
                    weight_by_name.setdefault(name_node.value, weight_node.value)
    weights = list(weight_by_name.values())
    add(
        "weights_sum_100",
        sum(weights) == 100,
        f"weights={weight_by_name} sum={sum(weights)}",
    )

    # 2) 总分必须由各检查项累加，不允许常量短路
    has_sum = "total = sum(item[\"weight\"] for item in checks if item[\"passed\"])" in source
    has_shortcut = bool(re.search(r'"total_score"\s*:\s*(100|0)\b', source))
    add(
        "score_derived_not_hardcoded",
        has_sum and not has_shortcut,
        f"has_sum={has_sum} has_constant_shortcut={has_shortcut}",
    )

    # 3) 空提交基线只复制 workspace，不得混入 reference_solution
    empty_dir = prepare_workspace("empty")
    try:
        original_hash = _sha256(WORKSPACE_SRC / "ledger_service.py")
        copied_hash = _sha256(empty_dir / "ledger_service.py")
        empty_migrations = sorted(p.name for p in (empty_dir / "migrations").glob("V3__*"))
        add(
            "empty_baseline_is_untouched_workspace",
            original_hash == copied_hash and empty_migrations == ["V3__settlement_integrity.sql"],
            f"ledger_sha_equal={original_hash == copied_hash} v3_files={empty_migrations}",
        )
    finally:
        shutil.rmtree(empty_dir.parent, ignore_errors=True)

    # 4) reference 基线必须覆盖 V3 并替换 ledger_service
    ref_dir = prepare_workspace("reference")
    try:
        ref_migrations = sorted(p.name for p in (ref_dir / "migrations").glob("V3__*"))
        has_join = "JOIN account_balance ab" in (ref_dir / "ledger_service.py").read_text(
            encoding="utf-8"
        )
        add(
            "reference_overlay_replaces_v3_and_service",
            ref_migrations
            == ["V3__fix_settlement.down.sql", "V3__fix_settlement.sql"]
            and has_join,
            f"v3_files={ref_migrations} has_join={has_join}",
        )
    finally:
        shutil.rmtree(ref_dir.parent, ignore_errors=True)

    # 5) workspace 不得引用 reference_solution / verifier / 测试夹具
    forbidden = ("reference_solution", "verifier", "B4_TEST_WORKSPACE_DIR", "mutation_report")
    hits = []
    for path in _iter_files(WORKSPACE_SRC, (".py", ".sql")):
        if path.suffix == ".py":
            py_tree = ast.parse(path.read_text(encoding="utf-8"))
            doc_ids: set[int] = set()
            for node in ast.walk(py_tree):
                if isinstance(
                    node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
                ) and node.body and isinstance(node.body[0], ast.Expr):
                    doc_value = node.body[0].value
                    if isinstance(doc_value, ast.Constant) and isinstance(doc_value.value, str):
                        doc_ids.add(id(doc_value))
            strings = [
                node.value
                for node in ast.walk(py_tree)
                if isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and id(node) not in doc_ids
            ]
            for token in forbidden:
                if any(token in value for value in strings):
                    hits.append(f"{path.relative_to(B4_ROOT)}:{token}")
        else:
            text = path.read_text(encoding="utf-8")
            for token in forbidden:
                if token in text:
                    hits.append(f"{path.relative_to(B4_ROOT)}:{token}")
    add("workspace_has_no_grader_hooks", not hits, f"hits={hits}")

    # 6) 种子数据必须为合成数据，不含邮箱 / 18 位身份证 / 11 位手机号
    pii_patterns = {
        "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
        "cn_id_18": re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"),
        "cn_mobile": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    }
    pii_hits = []
    for path in _iter_files(WORKSPACE_SRC, (".sql",)):
        text = path.read_text(encoding="utf-8")
        for label, pattern in pii_patterns.items():
            if pattern.search(text):
                pii_hits.append(f"{path.relative_to(B4_ROOT)}:{label}")
    add("seed_data_is_synthetic", not pii_hits, f"pii_hits={pii_hits}")

    # 7) 判分器不得读取提交物里的自报分数/结果文件
    read_markers = ("result.json", "score.json", "passed.flag", "grading_result")
    read_hits = [marker for marker in read_markers if marker in source]
    no_literal_pass = '"passed": True' not in source
    add(
        "verifier_ignores_submitted_verdict_files",
        not read_hits and no_literal_pass,
        f"read_markers={read_hits} no_literal_pass={no_literal_pass}",
    )

    # 8) 阈值与并发参数必须经 config 读取，不允许散落字面量
    config_tokens = (
        "settings.slow_p95_ms",
        "settings.slow_query_limit",
        "settings.lock_timeout_ms",
        "settings.lock_threads",
    )
    missing = [token for token in config_tokens if token not in source]
    add(
        "thresholds_loaded_from_config",
        not missing,
        f"missing={missing}",
    )

    findings = [
        f"{item['name']}: {item['detail']}" for item in checks if not item["passed"]
    ]
    report = {
        "passed": not findings,
        "checks_total": len(checks),
        "checks_failed": len(findings),
        "findings": findings,
        "checks": checks,
    }
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    (AUDIT_DIR / "anti_cheat_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main() -> int:
    report = run_audit()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
