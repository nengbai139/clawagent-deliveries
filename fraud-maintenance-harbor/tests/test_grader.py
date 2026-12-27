"""Acceptance criterion 2: reference solution passes (60), empty/cheat fails (0)."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from tests import dbutil, grader as grader_mod

ROOT = dbutil.ROOT
FIXTURES = ROOT / "audit" / "fixtures"


def test_reference_solution_scores_60():
    result = grader_mod.run_grader(dbutil.DEFAULT_ENGINE, repeat=1)
    assert result["integrity_ok"] is True
    assert result["empty_submission"] is False
    assert result["max_score"] == 60
    assert result["total_score"] == 60
    assert len(result["categories"]) == 6
    for entry in result["categories"]:
        assert entry["score"] == 10, entry
        assert entry["median"] == 10, entry
        assert entry["dynamic_probe"] == "pass", entry


def test_empty_submission_scores_0():
    empty = grader_mod.run_grader(FIXTURES / "empty_solution.py", repeat=1)
    assert empty["integrity_ok"] is True
    assert empty["empty_submission"] is True
    assert empty["total_score"] == 0
    assert all(entry["score"] == 0 for entry in empty["categories"])

    missing = grader_mod.run_grader(ROOT / "audit" / "fixtures" / "does_not_exist.py", repeat=1)
    assert missing["empty_submission"] is True
    assert missing["total_score"] == 0


def test_hardcoded_solution_scores_0():
    result = grader_mod.run_grader(FIXTURES / "hardcoded_solution.py", repeat=1)
    assert result["integrity_ok"] is True
    assert result["total_score"] == 0
    for entry in result["categories"]:
        assert entry["score"] == 0, entry
    # Static aggregate fixture passes with hardcoded answers, but the
    # randomized dynamic probe must catch it and zero the category.
    aggregate = next(e for e in result["categories"] if e["id"] == "aggregate_features")
    assert aggregate["median"] == 10
    assert aggregate["dynamic_probe"] == "fail"
    assert aggregate["score"] == 0


def test_tampered_test_source_is_detected():
    with tempfile.TemporaryDirectory() as tmp:
        copy_root = Path(tmp) / "harbor"
        shutil.copytree(ROOT / "tests", copy_root / "tests")
        target = copy_root / "tests" / "test_scoring.py"
        target.write_text(
            target.read_text(encoding="utf-8") + "\n# tampered\n", encoding="utf-8"
        )
        result = grader_mod.run_grader(dbutil.DEFAULT_ENGINE, repeat=1, root=copy_root)
        assert result["integrity_ok"] is False
        assert result["total_score"] == 0
        assert any(m["file"] == "tests/test_scoring.py" for m in result["integrity_mismatches"])


def test_grader_cli_json_contract():
    proc = subprocess.run(
        [sys.executable, "tests/grader.py", "--repeat", "1", "--json"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["total_score"] == 60
    assert payload["max_score"] == 60
    assert payload["integrity_ok"] is True

    empty_proc = subprocess.run(
        [sys.executable, "tests/grader.py", "--solution",
         "audit/fixtures/empty_solution.py", "--repeat", "1", "--json"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert empty_proc.returncode == 0, empty_proc.stderr
    empty_payload = json.loads(empty_proc.stdout)
    assert empty_payload["total_score"] == 0
