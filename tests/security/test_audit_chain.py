"""验收标准 4：篡改审计日志任意一行后，校验脚本能指出被篡改的位置。"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from app.security.audit import append_audit, verify_chain

ROOT = Path(__file__).resolve().parents[2]


def test_append_audit_builds_chain():
    rows = append_audit([
        {"action": "candidate.view", "actor_id": "u-1"},
        {"action": "candidate.export", "actor_id": "u-2"},
        {"action": "vault.detokenize", "actor_id": "u-1"},
    ])
    assert rows[0]["prev_hash"] is None
    assert rows[1]["prev_hash"] == rows[0]["row_hash"]
    assert rows[2]["prev_hash"] == rows[1]["row_hash"]
    assert verify_chain(rows) == []


def test_verify_chain_detects_tampered_row():
    rows = append_audit([
        {"action": "candidate.view", "actor_id": "u-1"},
        {"action": "candidate.export", "actor_id": "u-2"},
        {"action": "vault.detokenize", "actor_id": "u-1"},
    ])
    # 篡改第 2 行（下标 1）
    rows[1]["action"] = "candidate.view"
    assert verify_chain(rows) == [1]


def test_verify_script_intact_exits_zero(tmp_path):
    rows = append_audit([
        {"action": "candidate.view", "actor_id": "u-1"},
        {"action": "candidate.export", "actor_id": "u-2"},
    ])
    f = tmp_path / "intact.json"
    f.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "verify_audit_chain.py"), "--file", str(f)],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "audit chain: OK" in r.stdout


def test_verify_script_tampered_points_to_position(tmp_path):
    rows = append_audit([
        {"action": "candidate.view", "actor_id": "u-1"},
        {"action": "candidate.export", "actor_id": "u-2"},
        {"action": "vault.detokenize", "actor_id": "u-1"},
    ])
    rows[1]["target_id"] = "hacked"
    f = tmp_path / "tampered.json"
    f.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "verify_audit_chain.py"), "--file", str(f)],
        capture_output=True, text=True,
    )
    assert r.returncode == 1, r.stdout + r.stderr
    assert "tampered at index 1" in r.stdout


def test_record_audit_appends_only_chain_in_db(db_session):
    from app.security.audit import record_audit

    a = record_audit(db_session, action="candidate.view", actor_type="employee", actor_id="u-1")
    b = record_audit(db_session, action="candidate.export", actor_type="employee", actor_id="u-2")
    assert b.prev_hash == a.row_hash
    assert b.seq == a.seq + 1


def test_detect_anomalies_flags_bulk_view():
    from datetime import datetime, timedelta, timezone

    from app.security.audit import ACTION_CANDIDATE_VIEW, detect_anomalies

    now = datetime(2026, 12, 9, 12, 0, 0, tzinfo=timezone.utc)
    rows = [
        {"action": ACTION_CANDIDATE_VIEW, "actor_id": "u-1", "created_at": now - timedelta(seconds=s)}
        for s in range(25)
    ]
    alerts = detect_anomalies(rows, window_seconds=60, view_threshold=20, now=now)
    assert any(a["actor_id"] == "u-1" and a["count"] == 25 for a in alerts)
