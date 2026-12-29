import ast
import json
import subprocess
import sys
from pathlib import Path

from verifier import checks, mutation
from verifier.config import DEFAULTS, load_config
from verifier.run import run_verifier
from _harness import run_check

REQUIRED_DELIVERABLES = [
    "TASK.md",
    "SOURCES.md",
    "LICENSE.md",
    "package.json",
    "requirements.txt",
    "pytest.ini",
    "workspace/app.js",
    "workspace/app.json",
    "workspace/app.wxss",
    "workspace/sitemap.json",
    "workspace/pages/member/member.js",
    "workspace/pages/member/member.wxml",
    "workspace/pages/member/member.wxss",
    "workspace/pages/member/member.json",
    "workspace/pages/privileges/privileges.js",
    "workspace/pages/privileges/privileges.wxml",
    "workspace/pages/privileges/privileges.wxss",
    "workspace/pages/privileges/privileges.json",
    "workspace/services/memberService.js",
    "workspace/utils/storage.js",
    "workspace/data/seed.js",
    "reference_solution/pages/member/member.js",
    "reference_solution/pages/member/member.wxml",
    "verifier/run.py",
    "verifier/checks.py",
    "verifier/config.py",
    "verifier/mutation.py",
    "verifier/mock/wxMock.js",
    "verifier/alternative_solution/pages/member/member.js",
    "verifier/alternative_solution/pages/member/member.wxml",
    "test/conftest.py",
    "test/_harness.py",
    "test/test_member_page.py",
    "test/test_cache.py",
    "test/test_regression.py",
]


def test_load_error_and_not_found_states(submission_workspace):
    run_check(submission_workspace, checks.check_regression_error_states)


def test_privilege_tap_navigates_to_privileges_page(submission_workspace):
    run_check(submission_workspace, checks.check_regression_privilege_navigation)


def test_cache_miss_then_reload_hits_cache_without_extra_request(submission_workspace):
    run_check(submission_workspace, checks.check_regression_cache_miss_then_hit)


def test_package_deliverables_exist(package_root):
    for rel in REQUIRED_DELIVERABLES:
        assert (package_root / rel).is_file(), "缺少交付物：%s" % rel
    task_text = (package_root / "TASK.md").read_text(encoding="utf-8")
    assert "npm install" in task_text
    assert "pytest test/ -v" in task_text
    assert "python verifier/run.py --submission workspace --json" in task_text
    assert "python verifier/run.py --submission reference_solution --json" in task_text
    assert "workspace/" in task_text and "reference_solution/" in task_text and "verifier/" in task_text


def test_environment_starts_three_times_stably(submission_workspace):
    cfg = load_config()
    snapshots = []
    for _ in range(3):
        result = checks.run_scenario(
            submission_workspace,
            "load_network",
            now=cfg["now"],
            node=cfg["node"],
            timeout=cfg["timeout"],
        )
        assert result["ok"] is True, "第 %d 次启动失败：%s" % (len(snapshots) + 1, result.get("error"))
        snapshots.append(
            (
                result["data"]["member"],
                result["rendered"],
                result["storage"],
                result["requests"],
            )
        )
    assert snapshots[0] == snapshots[1] == snapshots[2]


def test_reference_verifier_three_rounds_reproducible():
    payload = run_verifier(submission="reference_solution", rounds=3)
    assert payload["status"] == "pass"
    assert payload["score"] == 100.0
    assert payload["rounds"] == 3
    assert len(payload["round_durations_ms"]) == 3
    assert all(item["rounds_passed"] == 3 for item in payload["details"])
    assert all(item["passed"] for item in payload["details"])


def test_verifier_check_registry_covers_requirements_and_regression():
    requirement = [name for name, _ in checks.REQUIREMENT_CHECKS]
    regression = [name for name, _ in checks.REGRESSION_CHECKS]
    assert len(requirement) == 12
    assert len(regression) == 3
    assert len(set(requirement + regression)) == 15
    assert any("upgrade" in name for name in requirement)
    assert any("legacy" in name for name in requirement)
    assert any("expiry" in name for name in requirement)
    assert any("error_states" in name for name in regression)
    assert any("navigation" in name for name in regression)


def test_baseline_workspace_scores_zero(package_root):
    completed = subprocess.run(
        [
            sys.executable,
            str(package_root / "verifier" / "run.py"),
            "--submission",
            "workspace",
            "--json",
            "--rounds",
            "1",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "fail"
    assert payload["score"] == 0.0
    assert payload["requirement_passed"] == 0


def test_reference_solution_scores_full_marks():
    payload = run_verifier(submission="reference_solution", rounds=1)
    assert payload["status"] == "pass"
    assert payload["score"] == 100.0


def test_alternative_correct_implementation_scores_full_marks():
    payload = run_verifier(submission="verifier/alternative_solution", rounds=1)
    assert payload["status"] == "pass"
    assert payload["score"] == 100.0


def test_six_mutants_are_killed():
    payload = mutation.run_mutants(rounds=1)
    assert payload["total"] == 6
    assert payload["killed"] == 6
    assert payload["survived"] == 0


def test_sources_and_license_cover_all_deliverable_files(package_root):
    sources_text = (package_root / "SOURCES.md").read_text(encoding="utf-8")
    license_text = (package_root / "LICENSE.md").read_text(encoding="utf-8")
    for rel in REQUIRED_DELIVERABLES:
        assert rel in sources_text, "SOURCES.md 未列出：%s" % rel
    assert "MIT" in license_text
    assert ("AI" in license_text and ("训练" in license_text or "training" in license_text))
    assert ("评测" in license_text or "evaluation" in license_text)
    task_text = (package_root / "TASK.md").read_text(encoding="utf-8")
    assert "虚构" in task_text
    assert "不包含" in task_text or "不含" in task_text


def test_verifier_config_env_driven_and_no_hardcoded_clock(package_root):
    custom = load_config(
        env={
            "B5_VERIFIER_ROUNDS": "5",
            "B5_VERIFIER_NOW": "1800000000000",
            "B5_VERIFIER_NODE": "/opt/node/bin/node",
            "B5_VERIFIER_TIMEOUT_SECONDS": "12",
        }
    )
    assert custom == {
        "rounds": 5,
        "now": 1800000000000,
        "node": "/opt/node/bin/node",
        "timeout": 12,
    }
    defaults = load_config(env={})
    assert defaults == DEFAULTS
    for rel in ("verifier/run.py", "verifier/checks.py", "verifier/mutation.py"):
        tree = ast.parse((package_root / rel).read_text(encoding="utf-8"))
        int_constants = [
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool)
        ]
        assert 1767000000000 not in int_constants, "%s 不应硬编码固定时钟" % rel
        if rel != "verifier/checks.py":
            assert 3 not in int_constants, "%s 不应硬编码默认轮数" % rel
    run_text = (package_root / "verifier" / "run.py").read_text(encoding="utf-8")
    assert "default=3" not in run_text
    assert "load_config()" in run_text
