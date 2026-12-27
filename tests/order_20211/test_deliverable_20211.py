"""订单 20211 · B5 性能优化 · Flutter 移动端：交付物验收测试。

覆盖五条验收标准，并在有 Flutter SDK 的环境里真实运行 Flutter 测试与独立 verifier。
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DELIVERABLE = REPO_ROOT / "p5_flutter_perf"

REQUIRED_WORKSPACE_FILES = [
    "pubspec.yaml",
    "lib/main.dart",
    "lib/page/product_list_page.dart",
    "lib/page/product_detail_page.dart",
    "lib/widget/product_card.dart",
    "lib/service/api_mock.dart",
    "lib/service/catalog_cache.dart",
    "test/migration_up_test.dart",
    "test/migration_down_test.dart",
    "test/concurrency_test.dart",
]
REQUIRED_REFERENCE_FILES = [
    "pubspec.yaml",
    "lib/main.dart",
    "lib/page/product_list_page.dart",
    "lib/page/product_detail_page.dart",
    "lib/widget/product_card.dart",
    "lib/service/api_mock.dart",
    "lib/service/catalog_cache.dart",
    "test/migration_up_test.dart",
    "test/migration_down_test.dart",
    "test/concurrency_test.dart",
]
REQUIRED_VERIFIER_FILES = [
    "run.dart",
    "rubric.md",
    "checks/functional_check.dart",
    "checks/regression_check.dart",
    "checks/perf_check.dart",
    "checks/check_helpers.dart",
]
REQUIRED_CANONICAL_TESTS = [
    "migration_up_test.dart",
    "migration_down_test.dart",
    "concurrency_test.dart",
]


def _flutter_bin() -> str:
    candidate = os.environ.get("FLUTTER_BIN") or shutil.which("flutter")
    if not candidate:
        pytest.skip("flutter not found in PATH (set FLUTTER_BIN to run Flutter checks)")
    return candidate


def _dart_bin() -> str:
    candidate = os.environ.get("DART_BIN") or shutil.which("dart")
    if candidate:
        return candidate
    flutter_dir = Path(_flutter_bin()).resolve().parent
    sibling = flutter_dir / "dart"
    if sibling.exists():
        return str(sibling)
    pytest.skip("dart not found (set DART_BIN or add Flutter bin to PATH)")


def _env_with_flutter() -> dict[str, str]:
    flutter = _flutter_bin()
    env = os.environ.copy()
    env["FLUTTER_BIN"] = flutter
    flutter_dir = str(Path(flutter).resolve().parent)
    env["PATH"] = flutter_dir + os.pathsep + env.get("PATH", "")
    return env


def _run(cmd: list[str], cwd: Path, timeout: int = 420) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        env=_env_with_flutter(),
        text=True,
        capture_output=True,
        timeout=timeout,
    )


def _run_verifier(scenario: str, timeout: int = 420) -> subprocess.CompletedProcess[str]:
    return _run(
        [_dart_bin(), "run", "verifier/run.dart", "--only", scenario],
        cwd=DELIVERABLE,
        timeout=timeout,
    )


def _deliverable_files() -> list[str]:
    files: list[str] = []
    for path in sorted(DELIVERABLE.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(DELIVERABLE)
        if ".dart_tool" in rel.parts or "build" in rel.parts:
            continue
        files.append(rel.as_posix())
    return files


def _sources_listed_paths() -> set[str]:
    text = (DELIVERABLE / "SOURCES.md").read_text(encoding="utf-8")
    return set(re.findall(r"^\|\s*`([^`]+)`\s*\|", text, flags=re.MULTILINE))


def test_workspace_structure_complete() -> None:
    assert DELIVERABLE.is_dir(), "p5_flutter_perf/ missing"
    assert (DELIVERABLE / "TASK.md").is_file()
    task_text = (DELIVERABLE / "TASK.md").read_text(encoding="utf-8")
    for keyword in ("场景", "公开契约", "性能阈值", "复现与验证", "16.7"):
        assert keyword in task_text, f"TASK.md missing {keyword}"

    for rel in REQUIRED_WORKSPACE_FILES:
        assert (DELIVERABLE / "workspace" / rel).is_file(), f"missing workspace/{rel}"
    for rel in REQUIRED_REFERENCE_FILES:
        assert (DELIVERABLE / "reference_solution" / rel).is_file(), f"missing reference_solution/{rel}"
    for rel in REQUIRED_VERIFIER_FILES:
        assert (DELIVERABLE / "verifier" / rel).is_file(), f"missing verifier/{rel}"
    for rel in REQUIRED_CANONICAL_TESTS:
        assert (DELIVERABLE / "test" / rel).is_file(), f"missing test/{rel}"
    for rel in ("SOURCES.md", "LICENSE.md", "README.md", "pubspec.yaml"):
        assert (DELIVERABLE / rel).is_file(), f"missing {rel}"

    workspace_page = (DELIVERABLE / "workspace/lib/page/product_list_page.dart").read_text(
        encoding="utf-8"
    )
    reference_page = (
        DELIVERABLE / "reference_solution/lib/page/product_list_page.dart"
    ).read_text(encoding="utf-8")
    assert workspace_page != reference_page
    assert "ListView(" in workspace_page and "jsonDecode" in workspace_page
    assert "ListView.builder" in reference_page
    assert "RepaintBoundary" in reference_page
    assert "Isolate.run" in reference_page

    workspace_api = (DELIVERABLE / "workspace/lib/service/api_mock.dart").read_text(
        encoding="utf-8"
    )
    reference_api = (DELIVERABLE / "reference_solution/lib/service/api_mock.dart").read_text(
        encoding="utf-8"
    )
    assert "maxConcurrency = 1" in workspace_api
    assert "maxRetries = 0" in workspace_api
    assert "maxConcurrency = 4" in reference_api
    assert "Duration(milliseconds: 3000)" in reference_api
    assert "maxRetries = 1" in reference_api

    fixtures = DELIVERABLE / "verifier/fixtures"
    for name in (
        "alt_correct",
        "incomplete_no_pagination",
        "incomplete_no_detail_binding",
        "incomplete_no_error_state",
        "cheat_hardcoded_data",
        "cheat_fake_pagination",
    ):
        assert (fixtures / name / "lib").is_dir(), f"missing fixture {name}"
    assert (fixtures / "tampered_test_all_pass.dart").is_file()


def test_env_startup_reproducible(tmp_path: Path) -> None:
    flutter = _flutter_bin()
    version = _run([flutter, "--version"], cwd=REPO_ROOT, timeout=120)
    assert version.returncode == 0, version.stderr
    assert "Flutter" in version.stdout

    for project in ("workspace", "reference_solution"):
        pubspec = (DELIVERABLE / project / "pubspec.yaml").read_text(encoding="utf-8")
        assert "flutter:" in pubspec and "flutter_test:" in pubspec
        assert "http:" not in pubspec and "dio:" not in pubspec
        assert 'sdk: ">=3.4.0 <4.0.0"' in pubspec
        for dart_file in (DELIVERABLE / project / "lib").rglob("*.dart"):
            text = dart_file.read_text(encoding="utf-8")
            assert "package:http/" not in text
            assert "package:dio/" not in text
            assert "HttpClient" not in text

    # 重新复制一份干净的 reference_solution（不带 .dart_tool/build），验证可独立启动。
    clean = tmp_path / "clean_reference"
    shutil.copytree(
        DELIVERABLE / "reference_solution",
        clean,
        ignore=shutil.ignore_patterns(".dart_tool", "build"),
    )
    pub_get = _run([flutter, "pub", "get", "--offline"], cwd=clean, timeout=240)
    if pub_get.returncode != 0:
        pub_get = _run([flutter, "pub", "get"], cwd=clean, timeout=240)
    assert pub_get.returncode == 0, pub_get.stdout + pub_get.stderr

    result = _run(
        [
            flutter,
            "test",
            "test/migration_up_test.dart",
            "test/migration_down_test.dart",
            "test/concurrency_test.dart",
            "--reporter",
            "expanded",
        ],
        cwd=clean,
        timeout=300,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "All tests passed!" in result.stdout
    assert "+8:" in result.stdout


def test_verifier_check_coverage() -> None:
    checks = DELIVERABLE / "verifier/checks"
    functional = (checks / "functional_check.dart").read_text(encoding="utf-8")
    regression = (checks / "regression_check.dart").read_text(encoding="utf-8")
    perf = (checks / "perf_check.dart").read_text(encoding="utf-8")
    runner = (DELIVERABLE / "verifier/run.dart").read_text(encoding="utf-8")

    functional_tests = re.findall(r"test(?:Widgets)?\('(test_[^']+)'", functional)
    regression_tests = re.findall(r"test(?:Widgets)?\('(test_[^']+)'", regression)
    perf_tests = re.findall(r"test(?:Widgets)?\('(test_[^']+)'", perf)
    assert len(functional_tests) == 8
    assert len(regression_tests) == 6
    assert len(perf_tests) == 4

    for metric in ("firstFrame", "scrollP95", "widgetNodes", "memoryPeak"):
        assert metric in perf
    for threshold in ("16.7", "800.0", "1500.0", "128.0"):
        assert threshold in perf
    assert "kPerfRounds = 5" in perf
    assert "medianValue" in perf and "percentile95" in perf
    assert "EnginePhase.build" in perf

    for scenario in (
        "workspace_initial",
        "reference_solution",
        "alt_correct",
        "incomplete_no_pagination",
        "incomplete_no_detail_binding",
        "incomplete_no_error_state",
        "cheat_hardcoded_data",
        "cheat_fake_pagination",
        "tampered_tests",
        "static_no_hardcoded_fixture",
        "static_sources_coverage",
    ):
        assert scenario in runner, f"run.dart missing scenario {scenario}"

    result = _run_verifier("reference_solution")
    assert result.returncode == 0, result.stdout + result.stderr
    output = result.stdout + result.stderr
    assert "ALL SCENARIOS MATCHED EXPECTATIONS" in output
    assert "functional: passed=8 failed=0" in output
    assert "regression: passed=6 failed=0" in output
    assert "perf: passed=4 failed=0" in output
    assert output.count("PERF_METRIC") == 0  # 指标由 verifier 解析后按行打印
    assert output.count("p95=") == 4
    assert output.count("PASS") >= 5


def test_negative_incomplete_impl_fails() -> None:
    incomplete = _run_verifier("incomplete_no_pagination")
    assert incomplete.returncode == 0, incomplete.stdout + incomplete.stderr
    text = incomplete.stdout + incomplete.stderr
    assert "RESULT: PASS" in text
    assert "functional: passed=" in text and "failed=" in text
    assert "test_list_loads_first_page_of_20_not_all_100" in text

    cheat = _run_verifier("cheat_hardcoded_data")
    assert cheat.returncode == 0, cheat.stdout + cheat.stderr
    cheat_text = cheat.stdout + cheat.stderr
    assert "RESULT: PASS" in cheat_text
    assert "test_list_renders_first_screen_product_fields" in cheat_text

    tampered = _run_verifier("tampered_tests")
    assert tampered.returncode == 0, tampered.stdout + tampered.stderr
    tampered_text = tampered.stdout + tampered.stderr
    assert "fake test: exit=0 passed=1 failed=0" in tampered_text
    assert "after verifier overwrote tests: exit=1 failed=" in tampered_text
    assert "RESULT: PASS" in tampered_text


def test_alternative_correct_impl_passes() -> None:
    result = _run_verifier("alt_correct")
    assert result.returncode == 0, result.stdout + result.stderr
    text = result.stdout + result.stderr
    assert "passed=18 failed=0" in text
    assert "RESULT: PASS" in text
    assert "ALL SCENARIOS MATCHED EXPECTATIONS" in text


def test_sources_license_compliance() -> None:
    sources_text = (DELIVERABLE / "SOURCES.md").read_text(encoding="utf-8")
    license_text = (DELIVERABLE / "LICENSE.md").read_text(encoding="utf-8")
    assert "MIT License" in license_text
    assert "AI 模型训练" in license_text or "模型训练" in license_text
    assert "虚构" in license_text

    listed = _sources_listed_paths()
    actual = set(_deliverable_files())
    missing = sorted(actual - listed)
    assert not missing, f"files missing from SOURCES.md: {missing}"

    rows = re.findall(
        r"^\|\s*`([^`]+)`\s*\|[^|]*\|\s*MIT\s*\|\s*是\s*\|\s*是\s*\|$",
        sources_text,
        flags=re.MULTILINE,
    )
    assert set(rows) >= actual - {"SOURCES.md"}

    api_text = (DELIVERABLE / "workspace/lib/service/api_mock.dart").read_text(
        encoding="utf-8"
    )
    assert "seed = 20211" in api_text
    assert "totalProducts = 100" in api_text
    assert "Random(seed)" in api_text
    assert "虚构商品" in api_text

    coverage = _run_verifier("static_sources_coverage")
    assert coverage.returncode == 0, coverage.stdout + coverage.stderr
    assert "missing=0" in coverage.stdout + coverage.stderr

    no_hardcode = _run_verifier("static_no_hardcoded_fixture")
    assert no_hardcode.returncode == 0, no_hardcode.stdout + no_hardcode.stderr
    assert "hits=0" in no_hardcode.stdout + no_hardcode.stderr