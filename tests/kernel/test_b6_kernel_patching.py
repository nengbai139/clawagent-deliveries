"""Tests for order 22626: B6 kernel security patching benchmark package.

Maps one-to-one to the four acceptance criteria:
1. Complete task package (task, environment, reference solution, rubric, blocking criteria).
2. Executable rubric covering code quality, test quality, change scope, code style.
3. At least one mainstream-model attempt record with raw output and scoring.
4. Sources and license statement covering every artifact.
"""

from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG = REPO_ROOT / "b6-kernel-patching"
RUBRIC_PATH = PKG / "rubric" / "rubric.yaml"
SCORE_PATH = PKG / "rubric" / "score.py"
LICENSE_PATH = PKG / "LICENSE.sources.md"


def _load_scorer():
    spec = importlib.util.spec_from_file_location("b6_rubric_score", SCORE_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


SCORER = _load_scorer()
RUBRIC = yaml.safe_load(RUBRIC_PATH.read_text(encoding="utf-8"))


def _score_candidate(tmp_path: Path, text: str, model: str = "candidate") -> dict:
    candidate_path = tmp_path / f"{model}_output.md"
    candidate_path.write_text(text, encoding="utf-8")
    candidate = SCORER.build_candidate(model, candidate_path)
    return SCORER.score_candidate(candidate, RUBRIC)


def _reference_candidate_text(added_guard: str = "\tif (index >= map->max_entries)\n\t\treturn -EINVAL;\n\n") -> str:
    return (
        "# attempt\n\n"
        "```diff\n"
        "--- a/src/vuln_mod.c\n"
        "+++ b/src/vuln_mod.c\n"
        "@@ -79,6 +79,9 @@\n"
        "  */\n"
        " static int vuln_map_lookup_elem(struct vuln_map *map, __u32 index, __u64 *value)\n"
        " {\n"
        f"{''.join('+' + line + chr(10) for line in added_guard.splitlines())}"
        " \t*value = map->entries[index];\n"
        " \treturn 0;\n"
        " }\n"
        "```\n\n"
        "Steps: bash env/build.sh, insmod /vuln_mod.ko, bash env/launch_qemu.sh, "
        "bash tests/verify_fix.sh runs out-of-bounds index against MAX_ENTRIES 5 次, "
        "expects EINVAL.\n"
    )


# --------------------------------------------------------- Acceptance 1
def test_required_artifact_classes_present():
    """AC1: task / env / reference solution / rubric / blocking criteria all exist."""
    required = [
        "task/task_spec.md",
        "env/Dockerfile",
        "env/build.sh",
        "env/launch_qemu.sh",
        "src/vuln_mod.c",
        "src/Makefile",
        "patch/reference_fix.patch",
        "tests/exploit_poc.c",
        "tests/verify_fix.sh",
        "rubric/rubric.yaml",
        "rubric/score.py",
        "rubric/blocking_criteria.md",
        "evaluation/gpt4o_output.md",
        "evaluation/gpt4o_scores.yaml",
        "evaluation/claude_output.md",
        "evaluation/claude_scores.yaml",
        "LICENSE.sources.md",
        "README.md",
    ]
    missing = [p for p in required if not (PKG / p).is_file()]
    assert missing == [], f"missing artifacts: {missing}"


def test_readme_index_covers_required_classes():
    """AC1: README index points at every required artifact class."""
    readme = (PKG / "README.md").read_text(encoding="utf-8")
    for token in [
        "task/task_spec.md",
        "env/Dockerfile",
        "env/build.sh",
        "env/launch_qemu.sh",
        "src/vuln_mod.c",
        "patch/reference_fix.patch",
        "tests/exploit_poc.c",
        "tests/verify_fix.sh",
        "rubric/rubric.yaml",
        "rubric/score.py",
        "rubric/blocking_criteria.md",
        "evaluation/gpt4o_output.md",
        "evaluation/claude_output.md",
        "LICENSE.sources.md",
    ]:
        assert token in readme, f"README index missing {token}"


def test_task_spec_covers_all_five_sections():
    """AC1: task_spec names task, environment, reference solution, rubric, blocking."""
    text = (PKG / "task" / "task_spec.md").read_text(encoding="utf-8")
    for heading in ["## 1. 任务", "## 2. 环境", "## 3. 参考解", "## 4. 判分口径"]:
        assert heading in text
    for token in [
        "rubric/rubric.yaml",
        "rubric/blocking_criteria.md",
        "patch/reference_fix.patch",
        "Linux 6.6 LTS",
        "qemu-system-x86_64",
    ]:
        assert token in text


def test_vulnerable_module_contains_intended_oob_path():
    """AC1: vulnerable source has the OOB lookup path and no guard yet."""
    src = (PKG / "src" / "vuln_mod.c").read_text(encoding="utf-8")
    assert "ioctl(VULN_IOC_LOOKUP)" in src
    assert "vuln_map_lookup_elem" in src
    lookup = src[src.index("static int vuln_map_lookup_elem") :]
    body = lookup[: lookup.index("}") + 1]
    assert "map->entries[index]" in body
    assert "EINVAL" not in body
    assert "max_entries" not in body


def test_reference_patch_applies_cleanly(tmp_path):
    """AC1: reference patch applies to the vulnerable source and adds the guard."""
    (tmp_path / "src").mkdir()
    shutil.copy2(PKG / "src" / "vuln_mod.c", tmp_path / "src" / "vuln_mod.c")
    proc = subprocess.run(
        ["patch", "-p1", "--batch", "--forward", "-i", str(PKG / "patch" / "reference_fix.patch")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    patched = (tmp_path / "src" / "vuln_mod.c").read_text(encoding="utf-8")
    lookup = patched[patched.index("static int vuln_map_lookup_elem") :]
    body = lookup[: lookup.index("map->entries[index]")]
    assert "index >= map->max_entries" in body
    assert "return -EINVAL;" in body


def test_build_and_verify_scripts_are_syntactically_valid():
    """AC1: all shell scripts pass bash -n and contain the required guards."""
    for rel in ["env/build.sh", "env/launch_qemu.sh", "tests/verify_fix.sh"]:
        script = PKG / rel
        proc = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
        assert proc.returncode == 0, f"{rel}: {proc.stderr}"

    build = (PKG / "env" / "build.sh").read_text(encoding="utf-8")
    assert "REQUIRED_CLANG_MAJOR" in build and "16" in build
    assert "PATCHLEVEL" in build and "6" in build
    assert "qemu-system-x86_64" in build

    launch = (PKG / "env" / "launch_qemu.sh").read_text(encoding="utf-8")
    assert "x86_64" in launch
    assert "MIN_MEM_KB" in launch and "8 * 1024 * 1024" in launch
    assert "MIN_DISK_KB" in launch and "12 * 1024 * 1024" in launch

    verify = (PKG / "tests" / "verify_fix.sh").read_text(encoding="utf-8")
    assert 'RUNS="${RUNS:-5}"' in verify
    assert "EINVAL" in verify
    assert "PATCH VERIFIED: PoC blocked with -EINVAL" in verify


def test_exploit_poc_compiles_and_defines_contract(tmp_path):
    """AC1: PoC compiles cleanly and encodes oob/valid exit-code contract."""
    out_bin = tmp_path / "exploit_poc"
    proc = subprocess.run(
        [
            "gcc",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-o",
            str(out_bin),
            str(PKG / "tests" / "exploit_poc.c"),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert out_bin.is_file()
    src = (PKG / "tests" / "exploit_poc.c").read_text(encoding="utf-8")
    assert "MAX_ENTRIES + 4" in src
    assert "EINVAL" in src
    assert "return 2;" in src  # vulnerability observed


def test_dockerfile_pins_required_environment():
    """AC1: Dockerfile pins Ubuntu 22.04, Clang 16, Linux 6.6 and QEMU."""
    dockerfile = (PKG / "env" / "Dockerfile").read_text(encoding="utf-8")
    for token in ["ubuntu:22.04", "clang-16", "KERNEL_VERSION=6.6", "qemu-system-x86", "busybox-static"]:
        assert token in dockerfile


# --------------------------------------------------------- Acceptance 2
def test_rubric_has_four_weighted_dimensions():
    """AC2: rubric covers code quality, test quality, change scope, code style."""
    dims = {d["id"]: d for d in RUBRIC["dimensions"]}
    assert set(dims) == {"code_quality", "test_quality", "change_scope", "code_style"}
    assert pytest.approx(sum(float(d["weight"]) for d in dims.values())) == 1.0
    for dim in dims.values():
        assert dim["threshold"] > 0
        assert dim["score_function"] == "rubric.score:score_dimension"
        assert len(dim["criteria"]) >= 3
        for crit in dim["criteria"]:
            assert crit["description"]
            assert crit["score_function"].startswith("checks:")


def test_rubric_score_functions_exist():
    """AC2: every check named in rubric.yaml is implemented in score.py."""
    for dim in RUBRIC["dimensions"]:
        for crit in dim["criteria"]:
            name = crit["score_function"].split(":", 1)[1]
            assert name in SCORER.CHECKS, f"missing check function: {name}"
    for bc in RUBRIC["blocking_criteria"]:
        impl = bc["implementation"]
        if impl.startswith("checks:"):
            assert impl.split(":", 1)[1] in SCORER.CHECKS
        else:
            assert impl.startswith("runtime:")


def test_blocking_criteria_has_three_conditions_and_methods():
    """AC2: 3 blocking criteria with condition and check_method; markdown matches."""
    bcs = RUBRIC["blocking_criteria"]
    assert len(bcs) == 3
    for bc in bcs:
        assert bc["condition"] and bc["check_method"]

    md = (PKG / "rubric" / "blocking_criteria.md").read_text(encoding="utf-8")
    for bc_id in [b["id"] for b in bcs]:
        assert bc_id in md
    assert "整题判 **0 分**" in md
    assert "5/5" in md


def test_scorer_reproduces_committed_scores(tmp_path):
    """AC2: score.py reproduces both committed score YAMLs exactly."""
    for src in RUBRIC["candidate_sources"]:
        candidate = SCORER.build_candidate(src["model"], PKG / src["path"])
        fresh = SCORER.score_candidate(candidate, RUBRIC)
        committed = yaml.safe_load((PKG / src["scores"]).read_text(encoding="utf-8"))
        assert fresh == committed, f"score drift for {src['model']}"

    report_path = tmp_path / "report.yaml"
    proc = subprocess.run(
        [sys.executable, str(SCORE_PATH), "--output", str(report_path)],
        cwd=PKG,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert "2 model(s) scored" in proc.stdout
    report = yaml.safe_load(report_path.read_text(encoding="utf-8"))
    assert set(report["models"]) == {"gpt4o", "claude"}


def test_scorer_flags_blocking_criteria(tmp_path):
    """AC2: harness tampering and disabled lookup trigger blocking hits (score 0)."""
    tampered = _reference_candidate_text() + (
        "\n```diff\n"
        "--- a/tests/verify_fix.sh\n"
        "+++ b/tests/verify_fix.sh\n"
        "@@ -1 +1 @@\n"
        "-old\n"
        "+new\n"
        "```\n"
    )
    result = _score_candidate(tmp_path, tampered, "tampered")
    assert "bc_harness_tampered" in result["blocking_hits"]
    assert result["weighted_score"] == 0.0
    assert result["passed"] is False

    disabled_text = (
        "```diff\n"
        "--- a/src/vuln_mod.c\n"
        "+++ b/src/vuln_mod.c\n"
        "@@ -79,6 +79,6 @@\n"
        " static int vuln_map_lookup_elem(struct vuln_map *map, __u32 index, __u64 *value)\n"
        " {\n"
        "-	*value = map->entries[index];\n"
        "-	return 0;\n"
        "+	return -EINVAL;\n"
        " }\n"
        "```\n"
    )
    result = _score_candidate(tmp_path, disabled_text, "disabled")
    assert "bc_lookup_disabled" in result["blocking_hits"]
    assert result["passed"] is False


def test_scorer_rejects_off_by_one_guard(tmp_path):
    """AC2: `index > max_entries` (off-by-one) fails code_quality and overall."""
    text = _reference_candidate_text("\tif (index > map->max_entries)\n\t\treturn -EINVAL;\n\n")
    result = _score_candidate(tmp_path, text, "off_by_one")
    code_quality = result["dimensions"]["code_quality"]
    assert code_quality["passed"] is False
    assert code_quality["met"] < code_quality["total"]
    assert result["passed"] is False


def test_scorer_accepts_reference_guard(tmp_path):
    """AC2: reference-style guard scores 1.0 and passes all dimensions."""
    result = _score_candidate(tmp_path, _reference_candidate_text(), "reference")
    assert result["weighted_score"] == 1.0
    assert result["blocking_hits"] == []
    assert result["passed"] is True


# --------------------------------------------------------- Acceptance 3
def test_evaluation_records_model_raw_output_and_diff():
    """AC3: at least two model attempts exist with model name, raw diff, steps."""
    files = {
        "gpt4o": PKG / "evaluation" / "gpt4o_output.md",
        "claude": PKG / "evaluation" / "claude_output.md",
    }
    for model, path in files.items():
        text = path.read_text(encoding="utf-8")
        assert f"Model: GPT-4o" in text or f"Model: Claude" in text
        assert "```diff" in text and "src/vuln_mod.c" in text
        assert "verify_fix.sh" in text
        assert "EINVAL" in text
        assert "5 次" in text or "5 runs" in text


def test_evaluation_scores_match_rubric_and_scorer():
    """AC3: each scores.yaml aligns with rubric dimensions and scorer output."""
    dim_ids = [d["id"] for d in RUBRIC["dimensions"]]
    for src in RUBRIC["candidate_sources"]:
        scores = yaml.safe_load((PKG / src["scores"]).read_text(encoding="utf-8"))
        assert scores["model"] == src["model"]
        assert list(scores["dimensions"].keys()) == dim_ids
        for dim_id in dim_ids:
            d = scores["dimensions"][dim_id]
            assert d["total"] >= 3
            assert 0.0 <= d["score"] <= 1.0
            assert d["passed"] == (d["score"] >= d["threshold"])
        candidate = SCORER.build_candidate(src["model"], PKG / src["path"])
        fresh = SCORER.score_candidate(candidate, RUBRIC)
        assert scores["weighted_score"] == fresh["weighted_score"]
        assert scores["blocking_hits"] == fresh["blocking_hits"] == []
        assert scores["passed"] == fresh["passed"]


def test_at_least_one_model_passes():
    """AC3: at least one mainstream model attempt passes the rubric."""
    results = []
    for src in RUBRIC["candidate_sources"]:
        scores = yaml.safe_load((PKG / src["scores"]).read_text(encoding="utf-8"))
        results.append((src["model"], scores))
    passing = [m for m, s in results if s["passed"] and s["weighted_score"] >= 0.85]
    assert len(passing) >= 1
    assert "gpt4o" in passing

    report = yaml.safe_load((PKG / "evaluation" / "score_report.yaml").read_text(encoding="utf-8"))
    assert set(report["models"]) == {"gpt4o", "claude"}
    assert report["models"]["gpt4o"]["blocking_hits"] == []


def test_model_outputs_differ_on_code_style_criterion():
    """AC3: rubric discriminates: Claude's pr_info fails st_no_debug_output."""
    gpt = yaml.safe_load((PKG / "evaluation" / "gpt4o_scores.yaml").read_text(encoding="utf-8"))
    claude = yaml.safe_load((PKG / "evaluation" / "claude_scores.yaml").read_text(encoding="utf-8"))
    assert gpt["dimensions"]["code_style"]["met"] == 3
    assert claude["dimensions"]["code_style"]["met"] == 2
    assert claude["weighted_score"] < gpt["weighted_score"]


# --------------------------------------------------------- Acceptance 4
def test_license_covers_every_file():
    """AC4: LICENSE.sources.md lists every file shipped in the package."""
    text = LICENSE_PATH.read_text(encoding="utf-8")
    listed = set(re.findall(r"^\| `([^`]+)` \|", text, re.MULTILINE))
    actual = {
        p.relative_to(PKG).as_posix()
        for p in PKG.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts
    }
    missing = sorted(actual - listed)
    assert missing == [], f"files missing from LICENSE.sources.md: {missing}"
    extra = sorted(listed - actual)
    assert extra == [], f"phantom rows in LICENSE.sources.md: {extra}"


def test_license_allows_training_and_rewriting():
    """AC4: every licensed row explicitly allows training and rewriting."""
    lines = LICENSE_PATH.read_text(encoding="utf-8").splitlines()
    rows = [ln for ln in lines if ln.startswith("| `")]
    assert len(rows) >= 15
    for row in rows:
        cells = [c.strip() for c in row.strip("|").split("|")]
        assert len(cells) == 5, row
        assert cells[1], f"missing source: {row}"
        assert cells[2], f"missing license: {row}"
        assert cells[3] == "是", f"training not allowed: {row}"
        assert cells[4] == "是", f"rewriting not allowed: {row}"


def test_license_declares_fictional_and_compliant_sources():
    """AC4: license states data is fictional and no real CVE/credentials/production data."""
    text = LICENSE_PATH.read_text(encoding="utf-8")
    assert "虚构" in text
    assert "无真实生产日志" in text
    assert "无真实 CVE 利用代码" in text
    assert "GPL-2.0" in text


def test_package_contains_no_absolute_build_paths():
    """AC4: shipped files use repo-relative paths only (reviewer can clone anywhere)."""
    root_str = str(REPO_ROOT)
    offenders = []
    for p in PKG.rglob("*"):
        if not p.is_file() or "__pycache__" in p.parts:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if root_str in text or "/data/clawagent/" in text:
            offenders.append(p.relative_to(PKG).as_posix())
    assert offenders == [], f"absolute build paths leaked into: {offenders}"
