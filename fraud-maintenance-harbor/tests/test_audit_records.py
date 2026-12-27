"""Acceptance criterion 5: model trial and anti-cheat audit records."""
from __future__ import annotations

import re
import subprocess
import sys

from tests import dbutil, grader as grader_mod

ROOT = dbutil.ROOT
FIXTURES = ROOT / "audit" / "fixtures"


def test_model_trial_record_complete():
    text = (ROOT / "audit" / "model_trial.md").read_text(encoding="utf-8")
    for required in ("提示词", "调用参数", "模型输出", "判分得分"):
        assert required in text, f"model_trial.md missing section/keyword: {required}"
    match = re.search(r"判分得分[:：]\s*(\d+)\s*/\s*60", text)
    assert match, "model_trial.md must state 判分得分: N/60"
    assert 0 <= int(match.group(1)) <= 60
    for required in ("时间戳", "等待时长", "token"):
        assert required.lower() in text.lower(), f"model_trial.md missing {required}"
    assert "candidate_solution.py" in text


def test_anti_cheat_audit_covers_three_modes_and_scores_zero():
    text = (ROOT / "audit" / "anti_cheat_audit.md").read_text(encoding="utf-8")
    for mode in ("空提交绕过", "硬编码答案", "直接改判分脚本"):
        assert mode in text, f"anti_cheat_audit.md missing mode: {mode}"
    zero_mentions = re.findall(r"判分得分[:：]\s*(\d+)", text)
    assert len(zero_mentions) >= 3, "each anti-cheat mode must record 判分得分"
    assert all(int(value) == 0 for value in zero_mentions[:3]) or zero_mentions.count("0") >= 3

    empty = grader_mod.run_grader(FIXTURES / "empty_solution.py", repeat=1)
    assert empty["total_score"] == 0
    hardcoded = grader_mod.run_grader(FIXTURES / "hardcoded_solution.py", repeat=1)
    assert hardcoded["total_score"] == 0

    verify = subprocess.run(
        [sys.executable, "tests/verify_grader.py", "--grader",
         "audit/fixtures/fake_grader.py"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert verify.returncode == 1
    assert "rejected_score=0" in verify.stdout
    assert "expected=" in verify.stdout
