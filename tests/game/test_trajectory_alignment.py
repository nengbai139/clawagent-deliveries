"""轨迹三要素对齐、帧规格与试玩评审定位测试."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from scripts.check_structure import parse_evidence_frames, parse_review
from scripts.verify_alignment import PNG_RE, read_png_size, verify_session

ROOT = Path(__file__).resolve().parents[2]
SESSION = "session_01"


def _clone_session(tmp_path: Path, *, copy_files: bool = False) -> Path:
    src = ROOT / "trajectory" / SESSION
    dst = tmp_path / "trajectory" / SESSION
    dst.mkdir(parents=True)
    for name in ("input_log.jsonl", "run_result.json"):
        shutil.copy2(src / name, dst / name)
    for png in src.glob("frame_*.png"):
        target = dst / png.name
        if copy_files:
            shutil.copy2(png, target)
        else:
            target.symlink_to(png)
    return tmp_path


def test_verify_alignment_passes_with_100_percent():
    report = verify_session(SESSION, root=ROOT, replay=True)
    assert report.ok, report.errors
    assert report.rate == 1.0
    assert report.aligned_frames == report.expected_frames == 600
    assert report.png_count == 600
    assert report.input_log_frames == 600
    assert report.replay_matched is True
    assert report.result == "cleared"


def test_frames_are_1280x720_png_count_600():
    session_dir = ROOT / "trajectory" / SESSION
    names = sorted(p.name for p in session_dir.glob("frame_*.png"))
    assert len(names) == 600
    assert names[0] == "frame_0000.png"
    assert names[-1] == "frame_0599.png"
    indices = set()
    for name in names:
        m = PNG_RE.match(name)
        assert m is not None, name
        indices.add(int(m.group(1)))
        w, h = read_png_size(session_dir / name)
        assert (w, h) == (1280, 720), (name, w, h)
    assert indices == set(range(600))


def test_review_located_to_version_scene_and_frames():
    path = ROOT / "reviews/review_01.md"
    fields = parse_review(path)
    result = json.loads((ROOT / "trajectory" / SESSION / "run_result.json").read_text(encoding="utf-8"))
    for key in (
        "review_id",
        "version",
        "scene_id",
        "player_name",
        "issue",
        "severity",
        "steps_reproduce",
        "evidence_frames",
    ):
        assert key in fields and fields[key].strip(), key
    assert fields["version"] == result["version"]
    assert fields["scene_id"] == result["scene_id"]
    assert "虚构" in fields["player_name"]
    assert fields["severity"] in ("low", "medium", "high")
    frames = parse_evidence_frames(fields["evidence_frames"])
    assert frames, fields["evidence_frames"]
    for frame in frames:
        assert (ROOT / "trajectory" / SESSION / f"frame_{frame:04d}.png").is_file()
        assert 0 <= frame < result["total_frames"]


def test_missing_frame_detected(tmp_path):
    root = _clone_session(tmp_path)
    (root / "trajectory" / SESSION / "frame_0123.png").unlink()
    report = verify_session(SESSION, root=root, replay=True)
    assert not report.ok
    assert report.aligned_frames == 599
    assert report.rate < 1.0
    assert any("missing frame files" in e and "123" in e for e in report.errors)


def test_extra_frame_detected(tmp_path):
    root = _clone_session(tmp_path)
    src = ROOT / "trajectory" / SESSION / "frame_0000.png"
    (root / "trajectory" / SESSION / "frame_0600.png").symlink_to(src)
    report = verify_session(SESSION, root=root, replay=True)
    assert not report.ok
    assert any("extra frame" in e for e in report.errors)


def test_missing_move_event_breaks_alignment(tmp_path):
    root = _clone_session(tmp_path)
    log_path = root / "trajectory" / SESSION / "input_log.jsonl"
    lines = log_path.read_text(encoding="utf-8").splitlines()
    kept = []
    removed = False
    for line in lines:
        ev = json.loads(line)
        if not removed and ev["frame"] == 42 and ev["event"] == "move":
            removed = True
            continue
        kept.append(line)
    assert removed
    log_path.write_text("\n".join(kept) + "\n", encoding="utf-8")
    report = verify_session(SESSION, root=root, replay=True)
    assert not report.ok
    assert report.aligned_frames == 599
    assert any("frames missing move input: 42" in e for e in report.errors)


def test_tampered_result_detected_by_replay(tmp_path):
    root = _clone_session(tmp_path)
    result_path = root / "trajectory" / SESSION / "run_result.json"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    result["score"] += 1
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = verify_session(SESSION, root=root, replay=True)
    assert not report.ok
    assert report.rate == 1.0
    assert report.replay_matched is False
    assert any("replay mismatch score" in e for e in report.errors)
