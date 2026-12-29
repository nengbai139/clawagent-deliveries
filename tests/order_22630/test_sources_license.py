"""Acceptance criterion 4: sources and authorization statements."""

from __future__ import annotations

from tests.order_22630.conftest import TASK_ROOT

SKIP_DIRS = {"__pycache__", "target", ".git", ".pytest_cache"}


def _deliverable_files() -> list[str]:
    files = []
    for path in sorted(TASK_ROOT.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.name.endswith(".pyc"):
            continue
        files.append(path.relative_to(TASK_ROOT).as_posix())
    return files


def test_sources_md_lists_every_deliverable_file():
    sources = (TASK_ROOT / "SOURCES.md").read_text(encoding="utf-8")
    files = _deliverable_files()
    assert len(files) >= 25
    missing = [rel for rel in files if rel not in sources]
    assert missing == [], f"SOURCES.md does not list: {missing}"
    for phrase in ("No real production data", "no valid credentials", "no personal data"):
        assert phrase in sources
    assert "training" in sources and "modification" in sources and "evaluation" in sources


def test_license_covers_training_modification_evaluation():
    license_text = (TASK_ROOT / "LICENSE.md").read_text(encoding="utf-8")
    assert "MIT License" in license_text
    assert "AI model training" in license_text
    assert "Modification / rewriting" in license_text
    assert "Evaluation / benchmarking" in license_text
    assert "Permission is hereby granted, free of charge" in license_text
    assert "Copyright (c) 2026" in license_text


def test_sources_declares_third_party_components_and_model_provenance():
    sources = (TASK_ROOT / "SOURCES.md").read_text(encoding="utf-8")
    assert "PyYAML" in sources and "MIT" in sources
    assert "1.75.0" in sources and "PSF" in sources
    assert "assets/model_trial_deepseek_flash.json" in sources
    assert "2026-12-29" in sources
    assert "Verifier CLI" in sources
    assert "Self-written" in sources
    assert "Third-party components" in sources
    assert "Authorisation statement" in sources
