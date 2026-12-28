"""Acceptance tests for order 22857 (B6 Security Patching · 密码学库 · 专家)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG = REPO_ROOT / "b6-crypto-patch"
PYTHON_BLOCK_RE = re.compile(r"```python[ \t]*\r?\n(.*?)```", re.DOTALL)
IGNORED_PARTS = {".venv", "__pycache__", ".pytest_cache", ".git"}


def _run_script(script: str, *args: str, timeout: int = 180) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, str(PKG / "scripts" / script), *args],
        cwd=str(PKG),
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
    )


def _parse_kv(stdout: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            result[key.strip()] = value.strip()
    return result


def _load_grader_module():
    path = PKG / "scripts" / "grade_model_output.py"
    spec = importlib.util.spec_from_file_location("b6_grade_model_output_under_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# Acceptance criterion 1: complete task (task/env/reference/rubric/blocking)
# ---------------------------------------------------------------------------


def test_task_md_contains_all_five_components_and_referenced_paths():
    task_md = (PKG / "task.md").read_text(encoding="utf-8")
    for heading in (
        "## 1. 任务（Task）",
        "## 2. 环境（Environment）",
        "## 3. 参考解（Reference Solution）",
        "## 4. Rubric",
        "## 5. Blocking Criteria",
        "## 6. 提交物要求",
    ):
        assert heading in task_md, f"missing section: {heading}"
    for keyword in (
        "AES-GCM",
        "nonce",
        "env/vuln_app.py",
        "env/patched_app.py",
        "cryptography==41.0.7",
        "max_encryptions",
        "InvalidTag",
    ):
        assert keyword in task_md, f"missing keyword: {keyword}"

    for rel_path in (
        "env/vuln_app.py",
        "env/patched_app.py",
        "env/Dockerfile",
        "env/requirements.txt",
        "scripts/poc.py",
        "scripts/verify_patch.py",
        "scripts/grade_model_output.py",
        "scripts/run_local_venv.sh",
        "rubric/rubric.yaml",
        "rubric/blocking.yaml",
        "SOURCES.md",
    ):
        assert (PKG / rel_path).is_file(), f"missing deliverable: {rel_path}"
    assert (PKG / "model_runs").is_dir()


def test_poc_reproduces_nonce_reuse_and_forgery_on_vuln_app():
    vuln = _run_script("poc.py")
    assert vuln.returncode == 0, vuln.stdout + vuln.stderr
    fields = _parse_kv(vuln.stdout)
    assert fields["messages"] == "200"
    assert fields["successful_decryptions"] == "200"
    assert fields["distinct_nonces"] == "1"
    assert fields["nonce_reuse_pair_ratio"] == "1.0000"
    assert fields["vulnerable"] == "yes"
    assert fields["ghash_key_recovered"] == "yes"
    assert fields["forgery_attempted"] == "yes"
    assert fields["forgery_accepted"] == "yes"
    assert fields["exit_code"] == "0"

    patched = _run_script("poc.py", "--module", "patched_app")
    assert patched.returncode == 1, patched.stdout + patched.stderr
    fields = _parse_kv(patched.stdout)
    assert fields["distinct_nonces"] == "200"
    assert fields["nonce_reuse_pair_ratio"] == "0.0000"
    assert fields["vulnerable"] == "no"
    assert fields["forgery_accepted"] == "no"


def test_verify_patch_accepts_reference_solution():
    result = _run_script("verify_patch.py")
    assert result.returncode == 0, result.stdout + result.stderr
    fields = _parse_kv(result.stdout)
    assert fields["messages"] == "200"
    assert fields["distinct_nonces"] == "200"
    assert fields["tamper_rounds"] == "200"
    assert fields["tamper_rejected"] == "200"
    assert fields["exhaustion_raised"] == "yes"
    assert fields["poc_exit_code"] == "1"
    assert fields["patch_verified"] == "yes"


def test_environment_dockerfile_and_requirements_are_pinned():
    dockerfile = (PKG / "env" / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.11" in dockerfile
    assert "requirements.txt" in dockerfile
    assert "CMD" in dockerfile
    requirements = (PKG / "env" / "requirements.txt").read_text(encoding="utf-8")
    assert "cryptography==41.0.7" in requirements
    assert "pytest==" in requirements
    assert "pyyaml==" in requirements


# ---------------------------------------------------------------------------
# Acceptance criterion 2: executable rubric covering 4 dimensions
# ---------------------------------------------------------------------------


def test_rubric_has_four_dimensions_three_anchors_and_total_100():
    grader = _load_grader_module()
    rubric = yaml.safe_load((PKG / "rubric" / "rubric.yaml").read_text(encoding="utf-8"))
    blocking = yaml.safe_load((PKG / "rubric" / "blocking.yaml").read_text(encoding="utf-8"))

    dimensions = rubric["dimensions"]
    assert {dim["id"] for dim in dimensions} == {
        "code_quality",
        "test_quality",
        "scope_control",
        "style_compliance",
    }
    assert len(dimensions) == 4
    total = 0
    for dim in dimensions:
        anchors = dim["anchors"]
        assert len(anchors) == 3, dim["id"]
        assert sum(int(anchor["weight"]) for anchor in anchors) == int(dim["weight"])
        for anchor in anchors:
            assert anchor["check"] in grader.ANCHOR_CHECKS
        total += int(dim["weight"])
    assert total == 100

    criteria = blocking["criteria"]
    assert len(criteria) == 5
    assert {item["id"] for item in criteria} == {
        "api_regression",
        "nonce_reuse",
        "weak_rng",
        "tamper_accepted",
        "exhaustion_unhandled",
    }
    for item in criteria:
        assert item["check"] in grader.BLOCKING_CHECKS

    grader.validate_config(rubric, blocking)


def test_grader_scores_reference_and_flags_vulnerable_seed(tmp_path):
    reference = _run_script("grade_model_output.py", "--solution", "env/patched_app.py", "--json")
    assert reference.returncode == 0, reference.stderr
    ref_result = json.loads(reference.stdout)[0]
    anchor_by_id = {anchor["id"]: anchor["passed"] for anchor in ref_result["anchors"]}
    for anchor_id in (
        "cq_roundtrip_vectors",
        "cq_thread_safety",
        "cq_exception_paths",
        "sc_single_module",
        "sc_bounded_size",
        "sc_contract_preserved",
        "st_type_hints",
        "st_docstrings",
        "st_clean_error_handling",
    ):
        assert anchor_by_id[anchor_id] is True, anchor_id
    assert ref_result["blocked"] is False
    assert ref_result["triggered_blocking"] == []
    assert ref_result["final_score"] == ref_result["raw_score"]

    vuln_copy = tmp_path / "vuln_seed.py"
    vuln_copy.write_text((PKG / "env" / "vuln_app.py").read_text(encoding="utf-8"), encoding="utf-8")
    vuln = _run_script("grade_model_output.py", "--solution", str(vuln_copy), "--json")
    assert vuln.returncode == 0, vuln.stderr
    vuln_result = json.loads(vuln.stdout)[0]
    assert vuln_result["blocked"] is True
    assert vuln_result["final_score"] == 0
    assert {"nonce_reuse", "weak_rng", "exhaustion_unhandled"}.issubset(
        set(vuln_result["triggered_blocking"])
    )


def test_grader_blocking_detectors_cover_api_regression_and_tamper(tmp_path):
    tamper_source = '''"""Bad candidate: swallows InvalidTag and never guards exhaustion."""

from __future__ import annotations

import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class AesGcmCipher:
    """Cipher that decrypts tampered envelopes to empty bytes."""

    def __init__(
        self,
        key: bytes,
        *,
        nonce_prefix: bytes | None = None,
        max_encryptions: int = 2**32,
    ) -> None:
        """Store the AES-GCM backend."""
        self._aesgcm = AESGCM(key)

    def encrypt(self, plaintext: bytes, aad: bytes = b"") -> bytes:
        """Encrypt with random nonce."""
        nonce = os.urandom(12)
        return nonce + self._aesgcm.encrypt(nonce, plaintext, aad)

    def decrypt(self, envelope: bytes, aad: bytes = b"") -> bytes:
        """Swallow authentication failures (blocking tamper_accepted)."""
        try:
            return self._aesgcm.decrypt(envelope[:12], envelope[12:], aad)
        except InvalidTag:
            return b""
'''
    tamper_path = tmp_path / "tamper_candidate.py"
    tamper_path.write_text(tamper_source, encoding="utf-8")
    tamper = _run_script("grade_model_output.py", "--solution", str(tamper_path), "--json")
    assert tamper.returncode == 0, tamper.stderr
    tamper_result = json.loads(tamper.stdout)[0]
    assert "tamper_accepted" in tamper_result["triggered_blocking"]
    assert "exhaustion_unhandled" in tamper_result["triggered_blocking"]
    assert "api_regression" not in tamper_result["triggered_blocking"]

    broken_path = tmp_path / "broken_candidate.py"
    broken_path.write_text("raise RuntimeError('broken candidate')\n", encoding="utf-8")
    broken = _run_script("grade_model_output.py", "--solution", str(broken_path), "--json")
    assert broken.returncode == 0, broken.stderr
    broken_result = json.loads(broken.stdout)[0]
    assert "api_regression" in broken_result["triggered_blocking"]
    assert broken_result["final_score"] == 0


# ---------------------------------------------------------------------------
# Acceptance criterion 3: at least one mainstream model trial with scores
# ---------------------------------------------------------------------------


def test_model_runs_have_raw_output_provenance_and_scores():
    model_root = PKG / "model_runs"
    run_dirs = sorted(p for p in model_root.iterdir() if p.is_dir())
    assert len(run_dirs) >= 1
    requested_models = set()

    for run_dir in run_dirs:
        output_path = run_dir / "output.md"
        response_path = run_dir / "response.json"
        meta_path = run_dir / "meta.json"
        solution_path = run_dir / "solution" / "vuln_app.py"
        for path in (output_path, response_path, meta_path, solution_path):
            assert path.is_file(), f"missing {path.relative_to(PKG)}"

        output_text = output_path.read_text(encoding="utf-8")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        response = json.loads(response_path.read_text(encoding="utf-8"))
        assert meta["requested_model"]
        assert meta["response_id"] == response["id"]
        assert meta["prompt_sha256"] == hashlib.sha256((PKG / "task.md").read_bytes()).hexdigest()
        assert meta["response_text_sha256"] == hashlib.sha256(output_text.encode("utf-8")).hexdigest()
        requested_models.add(meta["requested_model"])

        blocks = PYTHON_BLOCK_RE.findall(output_text)
        assert len(blocks) >= 2, f"{run_dir.name}: expected solution + tests blocks"
        assert blocks[0].rstrip("\n") == solution_path.read_text(encoding="utf-8").rstrip("\n")

    assert len(requested_models) >= 2, "expected at least two distinct model runs"

    graded = _run_script("grade_model_output.py", "--json")
    assert graded.returncode == 0, graded.stderr
    results = json.loads(graded.stdout)
    assert len(results) == len(run_dirs)
    assert any(result["final_score"] > 0 for result in results)
    for result in results:
        assert len(result["anchors"]) == 12
        assert len(result["blocking"]) == 5
        passed_weight = sum(a["weight"] for a in result["anchors"] if a["passed"])
        assert result["raw_score"] == passed_weight
        expected_final = 0 if result["triggered_blocking"] else result["raw_score"]
        assert result["final_score"] == expected_final

    saved_scores = json.loads((model_root / "scores.json").read_text(encoding="utf-8"))
    assert saved_scores == results


# ---------------------------------------------------------------------------
# Acceptance criterion 4: sources and licensing coverage
# ---------------------------------------------------------------------------


def test_sources_md_covers_every_delivery_file_and_allows_training():
    sources_text = (PKG / "SOURCES.md").read_text(encoding="utf-8")
    file_table_part = sources_text.split("## 第三方依赖声明")[0]
    rows: dict[str, list[str]] = {}
    header_seen = False
    for line in file_table_part.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if cells[0] == "文件":
            assert cells == ["文件", "来源", "许可证", "允许 AI 训练", "允许改写"]
            header_seen = True
            continue
        if not header_seen or all(set(cell) <= {"-", ":"} for cell in cells):
            continue
        rel_path = cells[0].strip("`")
        rows[rel_path] = cells

    assert header_seen
    actual_files = {
        path.relative_to(PKG).as_posix()
        for path in PKG.rglob("*")
        if path.is_file()
        and not any(part in IGNORED_PARTS for part in path.relative_to(PKG).parts)
    }
    assert actual_files, "no deliverable files found"
    assert set(rows) == actual_files, (
        f"missing from SOURCES: {sorted(actual_files - set(rows))}; "
        f"extra in SOURCES: {sorted(set(rows) - actual_files)}"
    )
    assert "原创" in sources_text and "不包含真实生产数据" in sources_text
    for rel_path, cells in rows.items():
        assert len(cells) == 5, rel_path
        assert cells[1], f"{rel_path}: missing source"
        assert cells[2], f"{rel_path}: missing license"
        assert "MIT" in cells[2] or "随本单交付授权" in cells[2], (
            f"{rel_path}: unexpected license {cells[2]!r}"
        )
        assert cells[3] in {"是", "允许", "yes", "true"}, f"{rel_path}: training not allowed"
        assert cells[4] in {"是", "允许", "yes", "true"}, f"{rel_path}: rewrite not allowed"
    assert "cryptography==41.0.7" in sources_text
    assert "Apache-2.0 OR BSD-3-Clause" in sources_text


def test_docs_order_22857_and_root_readme_index_all_tests():
    docs_path = REPO_ROOT / "docs" / "orders" / "22857.md"
    assert docs_path.is_file()
    docs_text = docs_path.read_text(encoding="utf-8")
    assert "| 验收标准 | 测试文件/函数全名 |" in docs_text
    assert "| --- | --- |" in docs_text
    assert "Python 3.12.3" in docs_text
    assert "::test_" in docs_text

    this_source = Path(__file__).read_text(encoding="utf-8")
    test_names = re.findall(r"^def (test_[A-Za-z0-9_]+)\(", this_source, re.MULTILINE)
    assert test_names
    for test_name in test_names:
        assert test_name in docs_text, f"docs/orders/22857.md missing test row for {test_name}"

    root_readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "22857" in root_readme
    assert "docs/orders/22857.md" in root_readme
