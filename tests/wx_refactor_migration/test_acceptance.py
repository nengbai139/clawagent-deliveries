"""订单 19995 验收测试：逐条校验 wx_refactor_migration 任务包交付物。

所有测试仅依赖 Python 标准库 + 系统 Node.js（>=18），通过子进程调用零依赖 verifier。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
WX_ROOT = REPO_ROOT / "wx_refactor_migration"
NODE = shutil.which("node") or "node"


def _clean_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    for key in list(env):
        if key.startswith("VERIFIER_"):
            env.pop(key, None)
    env.pop("NODE_OPTIONS", None)
    if extra:
        env.update(extra)
    return env


def _run_node(script: str, *args: str, env: dict[str, str] | None = None, timeout: int = 120):
    return subprocess.run(
        [NODE, script, *args],
        cwd=str(WX_ROOT),
        capture_output=True,
        text=True,
        timeout=timeout,
        env=_clean_env(env),
    )


def _step_status(output: str) -> dict[str, str]:
    status: dict[str, str] = {}
    for line in output.splitlines():
        match = re.match(r"^\s+(PASS|FAIL)\s+([a-z_]+\.[a-z0-9_]+)", line)
        if match:
            status[match.group(2)] = match.group(1)
    return status


def _normalize_timing(output: str) -> str:
    output = re.sub(r"elapsed_ms=[0-9.]+", "elapsed_ms=<ms>", output)
    output = re.sub(r"avg_ms=[0-9.]+", "avg_ms=<ms>", output)
    return output


def test_task_artifacts_complete():
    required_files = [
        "TASK.md",
        "SOURCES.md",
        "LICENSE.md",
        "package.json",
        "workspace/app.json",
        "workspace/app.js",
        "workspace/project.config.json",
        "workspace/data/members.json",
        "workspace/legacy/utils/api.js",
        "workspace/legacy/pages/member_list.js",
        "workspace/legacy/pages/member_list.wxml",
        "reference_solution/app.json",
        "reference_solution/app.js",
        "reference_solution/project.config.json",
        "reference_solution/data/members.json",
        "reference_solution/services/memberService.js",
        "reference_solution/services/store.js",
        "reference_solution/migrations/up.js",
        "reference_solution/migrations/down.js",
        "reference_solution/pages/member_list.js",
        "reference_solution/pages/member_list.wxml",
        "verifier/run.js",
        "verifier/lib/config.js",
        "verifier/lib/harness.js",
        "verifier/lib/store.js",
        "verifier/checks/functional_check.js",
        "verifier/checks/regression_check.js",
        "verifier/checks/migration_check.js",
        "verifier/checks/concurrency_check.js",
        "verifier/checks/baseline_check.js",
        "scripts/launch.js",
        "scripts/check_config.js",
    ]
    for rel in required_files:
        path = WX_ROOT / rel
        assert path.is_file(), f"missing artifact: {rel}"
        assert path.stat().st_size > 0, f"empty artifact: {rel}"

    task_doc = (WX_ROOT / "TASK.md").read_text(encoding="utf-8")
    assert len(task_doc) > 1000, "TASK.md 任务说明过短"
    for keyword in ("场景背景", "初始 workspace", "目标契约", "验收判据", "运行与复现"):
        assert keyword in task_doc, f"TASK.md 缺少章节: {keyword}"

    for app_dir, expected_page in (
        ("workspace", "legacy/pages/member_list"),
        ("reference_solution", "pages/member_list"),
    ):
        app_json = json.loads((WX_ROOT / app_dir / "app.json").read_text(encoding="utf-8"))
        project_config = json.loads(
            (WX_ROOT / app_dir / "project.config.json").read_text(encoding="utf-8")
        )
        assert app_json["pages"] == [expected_page]
        assert project_config["compileType"] == "miniprogram"
        assert str(project_config["libVersion"]).startswith("3.5")
        assert (WX_ROOT / app_dir / f"{expected_page}.js").is_file()
        assert (WX_ROOT / app_dir / f"{expected_page}.wxml").is_file()

    seed = json.loads((WX_ROOT / "workspace/data/members.json").read_text(encoding="utf-8"))
    assert isinstance(seed, list) and len(seed) == 12
    for item in seed:
        assert {"memberCode", "name", "level", "status", "createdAt", "updatedAt"} <= set(item)


def test_env_startup_reproducible():
    version = subprocess.run([NODE, "--version"], capture_output=True, text=True, check=True).stdout
    major = int(re.match(r"v(\d+)", version.strip()).group(1))
    assert major >= 18, f"Node.js >= 18 required, got {version.strip()}"

    baseline_first = _run_node("verifier/run.js", "--baseline")
    baseline_second = _run_node("verifier/run.js", "--baseline")
    assert baseline_first.returncode == 0, baseline_first.stdout + baseline_first.stderr
    assert baseline_second.returncode == 0, baseline_second.stdout + baseline_second.stderr
    assert _normalize_timing(baseline_first.stdout) == _normalize_timing(baseline_second.stdout)
    for expected in (
        "baseline.app_config_valid",
        "baseline.legacy_api_ignores_pagination",
        "baseline.legacy_page_renders_all_on_load",
        "baseline.legacy_duplicate_code_allowed",
        "baseline.legacy_delete_is_hard_delete",
        "baseline.legacy_concurrent_duplicate_inserts",
        "baseline.startup_no_network",
        "[baseline] PASS 7/7",
        "[result] PASS",
    ):
        assert expected in baseline_first.stdout, f"baseline output missing: {expected}"

    workspace_launch = _run_node("scripts/launch.js", "--app", "workspace")
    assert workspace_launch.returncode == 0, workspace_launch.stdout + workspace_launch.stderr
    assert "data_list=12" in workspace_launch.stdout
    assert "total=12" in workspace_launch.stdout
    assert "seeded=12" in workspace_launch.stdout
    assert "requests=0" in workspace_launch.stdout

    reference_launch = _run_node("scripts/launch.js", "--app", "reference_solution")
    assert reference_launch.returncode == 0, reference_launch.stdout + reference_launch.stderr
    assert "data_list=5" in reference_launch.stdout
    assert "total=12" in reference_launch.stdout
    assert "page=1" in reference_launch.stdout
    assert "pageSize=5" in reference_launch.stdout
    assert "requests=0" in reference_launch.stdout

    package_json = json.loads((WX_ROOT / "package.json").read_text(encoding="utf-8"))
    assert not package_json.get("dependencies"), "verifier 必须零外部运行时依赖"
    assert not package_json.get("devDependencies"), "verifier 必须零外部开发依赖"

    builtins = {"assert", "fs", "path", "child_process"}
    external_requires: list[str] = []
    for js_file in sorted(WX_ROOT.rglob("*.js")):
        if "fixtures" in js_file.parts:
            continue
        source = js_file.read_text(encoding="utf-8")
        for match in re.finditer(r"require\(['\"]([^'\"]+)['\"]\)", source):
            target = match.group(1)
            if target.startswith("."):
                continue
            if target not in builtins:
                external_requires.append(f"{js_file.relative_to(WX_ROOT)}:{target}")
    assert external_requires == [], f"发现第三方 require: {external_requires}"


def test_verifier_covers_functional_regression_migration_concurrency():
    result = _run_node("verifier/run.js")
    assert result.returncode == 0, result.stdout + result.stderr
    output = result.stdout

    for check_name in ("functional", "regression", "migration", "concurrency"):
        check_file = WX_ROOT / "verifier/checks" / f"{check_name}_check.js"
        assert check_file.is_file() and check_file.stat().st_size > 0
        assert f"[check] {check_name}" in output
        assert re.search(rf"\[{check_name}\] PASS (\d+)/\1", output), f"{check_name} 未全绿"

    assert "error_rate=0.0000" in output
    assert "threshold<=0.005" in output
    assert re.search(r"elapsed_ms=[0-9.]+", output)

    status = _step_status(output)
    must_pass = [
        "functional.get_members_default_shape",
        "functional.pagination_page_0_degrades_to_1",
        "functional.pagination_page_size_1_boundary",
        "functional.pagination_out_of_range_returns_empty",
        "functional.pagination_covers_all_active_unique",
        "functional.create_member_persists",
        "functional.create_duplicate_code_rejected",
        "functional.remove_member_soft_deletes",
        "functional.remove_member_is_idempotent",
        "regression.page_source_no_legacy_api_coupling",
        "regression.service_pagination_not_legacy_full_list",
        "regression.page_onload_uses_paginated_service",
        "regression.page_next_prev_reach_bottom_interaction",
        "regression.page_pull_down_refresh_and_remove_interaction",
        "migration.empty_store_schema_initially_empty",
        "migration.up_creates_schema_and_seeds",
        "migration.up_enforces_unique_index",
        "migration.up_is_idempotent",
        "migration.down_rolls_back_schema_and_data",
        "migration.down_is_idempotent",
        "migration.up_after_down_is_reversible",
        "concurrency.same_code_single_winner_round_1",
        "concurrency.same_code_single_winner_round_2",
        "concurrency.same_code_single_winner_round_3",
        "concurrency.row_lock_serializes_same_code_writes",
        "concurrency.distinct_codes_all_succeed",
        "concurrency.performance_budget",
        "concurrency.get_members_latency",
    ]
    for step_name in must_pass:
        assert status.get(step_name) == "PASS", f"步骤未通过或缺失: {step_name}"
    assert re.search(r"concurrency\.performance_budget \([^)]*elapsed_ms=[0-9.]+", output)
    assert re.search(r"concurrency\.get_members_latency \([^)]*avg_ms=[0-9.]+", output)
    assert "FAIL" not in output


def test_negative_incomplete_impl_fails():
    result = _run_node("verifier/run.js", "--fixture", "incomplete")
    assert result.returncode != 0, "不完整实现必须判失败"
    output = result.stdout
    assert "[result] FAIL" in output
    status = _step_status(output)

    for check_name in ("functional", "regression", "migration", "concurrency"):
        assert re.search(rf"\[{check_name}\] FAIL \d+/\d+", output), f"{check_name} 应判 FAIL"

    must_fail = [
        "functional.get_members_default_shape",
        "functional.pagination_page_size_1_boundary",
        "functional.create_duplicate_code_rejected",
        "functional.remove_member_soft_deletes",
        "regression.service_pagination_not_legacy_full_list",
        "migration.up_creates_schema_and_seeds",
        "migration.up_enforces_unique_index",
        "migration.down_rolls_back_schema_and_data",
        "concurrency.same_code_single_winner_round_1",
        "concurrency.row_lock_serializes_same_code_writes",
    ]
    for step_name in must_fail:
        assert status.get(step_name) == "FAIL", f"不完整实现应失败于: {step_name}"

    rate_match = re.search(r"error_rate=([0-9.]+)", output)
    assert rate_match and float(rate_match.group(1)) > 0.005


def test_negative_evasive_impl_fails():
    result = _run_node("verifier/run.js", "--fixture", "evasive")
    assert result.returncode != 0, "规避实现必须判失败"
    output = result.stdout
    assert "[result] FAIL" in output
    status = _step_status(output)

    superficial_pass = [
        "functional.get_members_default_shape",
        "functional.pagination_page_0_degrades_to_1",
        "functional.pagination_page_size_1_boundary",
        "migration.up_creates_schema_and_seeds",
    ]
    for step_name in superficial_pass:
        assert status.get(step_name) == "PASS", f"规避实现应通过表面步骤（用于证明不是脚本崩溃）: {step_name}"

    must_fail = [
        "functional.create_member_persists",
        "functional.remove_member_soft_deletes",
        "concurrency.same_code_single_winner_round_1",
        "concurrency.row_lock_serializes_same_code_writes",
        "concurrency.distinct_codes_all_succeed",
    ]
    for step_name in must_fail:
        assert status.get(step_name) == "FAIL", f"规避实现应被行为检查抓住: {step_name}"
    assert re.search(r"\[functional\] FAIL", output)
    assert re.search(r"\[concurrency\] FAIL", output)


def test_alt_correct_impl_passes():
    reference_service = (WX_ROOT / "reference_solution/services/memberService.js").read_text(
        encoding="utf-8"
    )
    alt_service = (WX_ROOT / "verifier/fixtures/alt_correct/services/memberService.js").read_text(
        encoding="utf-8"
    )
    assert reference_service != alt_service
    assert "withRowLock" in reference_service and "class MemberService" not in reference_service
    assert "class MemberService" in alt_service and "serialWrite" in alt_service

    reference_page = (WX_ROOT / "reference_solution/pages/member_list.js").read_text(encoding="utf-8")
    alt_page = (WX_ROOT / "verifier/fixtures/alt_correct/pages/member_list.js").read_text(
        encoding="utf-8"
    )
    assert reference_page != alt_page

    result = _run_node("verifier/run.js", "--fixture", "alt_correct")
    assert result.returncode == 0, result.stdout + result.stderr
    output = result.stdout
    assert "FAIL" not in output
    assert "[result] PASS" in output
    for check_name in ("functional", "regression", "migration", "concurrency"):
        assert re.search(rf"\[{check_name}\] PASS (\d+)/\1", output)
    assert "error_rate=0.0000" in output


def test_sources_license_compliance():
    actual_files = sorted(
        p.relative_to(WX_ROOT).as_posix() for p in WX_ROOT.rglob("*") if p.is_file()
    )
    sources = (WX_ROOT / "SOURCES.md").read_text(encoding="utf-8")
    license_doc = (WX_ROOT / "LICENSE.md").read_text(encoding="utf-8")

    assert "| 文件 | 来源 | 许可证 | 允许训练 | 允许改写 |" in sources
    rows = re.findall(
        r"^\|\s*`([^`]+)`\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|$",
        sources,
        flags=re.MULTILINE,
    )
    assert rows, "SOURCES.md 未解析到逐文件表格"
    listed = {row[0] for row in rows}
    assert listed == set(actual_files), (
        f"SOURCES 列表与文件不一致: missing={sorted(set(actual_files) - listed)} "
        f"extra={sorted(listed - set(actual_files))}"
    )
    for path, source, license_name, train, rewrite in rows:
        assert source.strip(), f"{path} 缺少来源"
        assert license_name.strip() in {"MIT", "CC0-1.0"}, f"{path} 许可证不在允许列表"
        assert train.strip() == "是", f"{path} 未允许训练"
        assert rewrite.strip() == "是", f"{path} 未允许改写"

    for phrase in ("MIT License", "CC0 1.0", "AI 模型训练", "改写"):
        assert phrase in license_doc, f"LICENSE.md 缺少: {phrase}"
    assert "第三方" in license_doc

    data_files = sorted(WX_ROOT.rglob("members.json"))
    assert len(data_files) == 5  # workspace + reference_solution + 3 fixtures
    phone_pattern = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
    email_pattern = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    secret_pattern = re.compile(r"AKIA[A-Z0-9]{16}|sk-[A-Za-z0-9]{10,}|BEGIN [A-Z ]*PRIVATE KEY")
    for data_file in data_files:
        raw = data_file.read_text(encoding="utf-8")
        assert not phone_pattern.search(raw), f"{data_file} 疑似包含手机号"
        assert not email_pattern.search(raw), f"{data_file} 疑似包含邮箱"
        assert not secret_pattern.search(raw), f"{data_file} 疑似包含凭证"
        records = json.loads(raw)
        assert len(records) == 12
        for record in records:
            assert "虚构" in record["name"], "样例姓名必须标注虚构"
            assert re.fullmatch(r"M2026\d{3}", record["memberCode"])

    for text_file in (
        WX_ROOT / "TASK.md",
        WX_ROOT / "SOURCES.md",
        WX_ROOT / "LICENSE.md",
        WX_ROOT / "workspace/README.md",
    ):
        text = text_file.read_text(encoding="utf-8")
        assert not secret_pattern.search(text)


def test_config_env_overridable_no_hardcoded_thresholds():
    check = _run_node("scripts/check_config.js")
    assert check.returncode == 0, check.stdout + check.stderr
    for expected in (
        "forbidden_literals_outside_config=0 PASS",
        "process_env_reads_outside_config=0 PASS",
        "defaults_match_documented=true PASS",
        "env_override_effective=true PASS",
        "runtime_output_reflects_override=true PASS",
        "check_config: result=PASS",
    ):
        assert expected in check.stdout, f"check_config 输出缺少: {expected}"

    defaults = _run_node("verifier/run.js")
    assert defaults.returncode == 0
    assert "store_delay_ms=2" in defaults.stdout
    assert "concurrency_workers=15" in defaults.stdout

    overridden = _run_node(
        "verifier/run.js",
        env={
            "VERIFIER_STORE_DELAY_MS": "0",
            "VERIFIER_CONCURRENCY_WORKERS": "5",
            "VERIFIER_CONCURRENCY_ROUNDS": "1",
            "VERIFIER_DISTINCT_WORKERS": "3",
            "VERIFIER_LATENCY_SAMPLES": "5",
            "VERIFIER_ERROR_RATE_THRESHOLD": "0.01",
            "VERIFIER_PERF_BUDGET_MS": "9000",
            "VERIFIER_GET_AVG_THRESHOLD_MS": "120",
        },
    )
    assert overridden.returncode == 0, overridden.stdout + overridden.stderr
    assert "store_delay_ms=0" in overridden.stdout
    assert "concurrency_workers=5" in overridden.stdout
    assert "concurrency_rounds=1" in overridden.stdout
    assert "error_rate_threshold=0.01" in overridden.stdout
    assert "perf_budget_ms=9000" in overridden.stdout
    assert "get_avg_threshold_ms=120" in overridden.stdout
    assert "concurrency.same_code_single_winner_round_1" in overridden.stdout
    assert "concurrency.same_code_single_winner_round_2" not in overridden.stdout
    assert "workers=5 success=1 duplicate=4" in overridden.stdout
    assert "[result] PASS" in overridden.stdout
