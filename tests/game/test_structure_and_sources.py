"""结构说明、可供量、来源与授权覆盖测试."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from scripts.check_structure import (
    SOURCE_COVERAGE_TOKENS,
    check_all,
    check_sources_license,
)

ROOT = Path(__file__).resolve().parents[2]


def test_check_structure_passes_5_of_5():
    summary = check_all(ROOT)
    assert summary["ok"] is True
    assert summary["passed"] == summary["total"] == 5
    for item in summary["checks"]:
        assert item["ok"], (item["name"], item["errors"])


def test_available_quantity_matches_trajectory_sessions():
    text = (ROOT / "STRUCTURE.md").read_text(encoding="utf-8")
    m = re.search(r"可供量[：:]\s*(\d+)\s*套[（(]\s*(\d+)\s*条", text)
    assert m is not None
    declared_sets, declared_sessions = int(m.group(1)), int(m.group(2))
    actual = sorted((ROOT / "trajectory").glob("session_*"))
    assert declared_sets == declared_sessions == len(actual) == 1
    sid_match = re.search(r"可供量[^\n]*?session_id=([a-z0-9_]+)", text)
    assert sid_match is not None
    sid = sid_match.group(1)
    assert (ROOT / "trajectory" / sid).is_dir()
    result = json.loads((ROOT / "trajectory" / sid / "run_result.json").read_text(encoding="utf-8"))
    frames = re.search(r"可供量[^\n]*?(\d+)\s*帧", text)
    assert frames is not None and int(frames.group(1)) == result["total_frames"] == 600
    assert "1 条完整一局" in text


def test_sources_and_license_cover_deliverables_and_allow_training():
    assert check_sources_license(ROOT) == []
    sources = (ROOT / "SOURCES.md").read_text(encoding="utf-8")
    license_text = (ROOT / "LICENSE.md").read_text(encoding="utf-8")
    for token in SOURCE_COVERAGE_TOKENS:
        assert token in sources, token
    assert "frame_0000.png" in sources and "frame_0599.png" in sources
    assert "seed" in sources and "20261228" in sources
    for phrase in ("允许训练", "允许改写", "自建", "无真实生产数据", "无个人隐私"):
        assert phrase in sources, phrase
    for phrase in ("允许 AI 模型训练", "允许改写加工", "来源可追溯", "无真实生产数据", "无个人隐私"):
        assert phrase in license_text, phrase


def test_quantity_mismatch_is_rejected(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    for name in ("casual_expert_game", "trajectory", "reviews", "scripts"):
        (root / name).symlink_to(ROOT / name)
    for name in ("SOURCES.md", "LICENSE.md"):
        shutil.copy2(ROOT / name, root / name)
    text = (ROOT / "STRUCTURE.md").read_text(encoding="utf-8")
    tampered = re.sub(
        r"可供量[：:]\s*1\s*套[（(]\s*1\s*条",
        "可供量：2 套（2 条",
        text,
    )
    (root / "STRUCTURE.md").write_text(tampered, encoding="utf-8")
    summary = check_all(root)
    assert summary["ok"] is False
    assert summary["passed"] == 4
    structure_check = [c for c in summary["checks"] if "结构说明" in c["name"]][0]
    assert any("可供量" in e and "actual sessions" in e for e in structure_check["errors"])
