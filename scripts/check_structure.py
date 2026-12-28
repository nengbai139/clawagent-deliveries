#!/usr/bin/env python3
"""核对 §2 五项交付物、可供量、评审版本场景与来源授权覆盖.

五项检查：
1. 可运行工程：casual_expert_game/（Unity 脚本 + ProjectSettings + headless 引擎/入口）
2. 轨迹录制：trajectory/session_01/ 三要素对齐（调用 verify_alignment）
3. 试玩评审：reviews/review_01.md 字段齐全、可定位 version/scene_id/evidence_frames
4. 结构说明：STRUCTURE.md 含目录树/对齐规则/字段表/版本场景表/可供量，且可供量与
   实际 trajectory 会话数一致
5. 来源授权：SOURCES.md + LICENSE.md 覆盖全部交付物并声明允许训练、允许改写加工

用法（仓库根目录）：
    python scripts/check_structure.py
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.verify_alignment import verify_session  # noqa: E402

GAME_FILES = [
    "casual_expert_game/Assets/Scripts/GameManager.cs",
    "casual_expert_game/Assets/Scripts/ScoreCounter.cs",
    "casual_expert_game/ProjectSettings/ProjectVersion.txt",
    "casual_expert_game/engine/__init__.py",
    "casual_expert_game/engine/game.py",
    "casual_expert_game/engine/autoplay.py",
    "casual_expert_game/engine/render.py",
    "casual_expert_game/run_game.py",
]
TRAJECTORY_KEY_FILES = [
    "trajectory/session_01/input_log.jsonl",
    "trajectory/session_01/run_result.json",
]
REVIEW_FILE = "reviews/review_01.md"
STRUCTURE_FILE = "STRUCTURE.md"
SOURCES_FILE = "SOURCES.md"
LICENSE_FILE = "LICENSE.md"
GAME_SCRIPTS_EXTRA = [
    "scripts/record_trajectory.py",
    "scripts/verify_alignment.py",
    "scripts/check_structure.py",
]

REVIEW_REQUIRED_FIELDS = [
    "review_id",
    "version",
    "scene_id",
    "player_name",
    "issue",
    "severity",
    "steps_reproduce",
    "evidence_frames",
]

SOURCE_COVERAGE_TOKENS = [
    "casual_expert_game/",
    "trajectory/session",
    "reviews/review_01.md",
    "STRUCTURE.md",
    "SOURCES.md",
    "LICENSE.md",
    "scripts/record_trajectory.py",
    "scripts/verify_alignment.py",
    "scripts/check_structure.py",
]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def parse_review(path: Path) -> Dict[str, str]:
    fields: Dict[str, str] = {}
    for line in _read(path).splitlines():
        m = re.match(r"^\s*-\s*([a-z_]+)\s*:\s*(.+?)\s*$", line)
        if m:
            key, value = m.group(1), m.group(2)
            if key not in fields:
                fields[key] = value
    return fields


def parse_evidence_frames(value: str) -> List[int]:
    return [int(x) for x in re.findall(r"\d+", value)]


def check_game_project(root: Path) -> List[str]:
    errors: List[str] = []
    for rel in GAME_FILES:
        if not (root / rel).is_file():
            errors.append(f"missing game file: {rel}")
    gm = root / "casual_expert_game/Assets/Scripts/GameManager.cs"
    if gm.is_file():
        text = _read(gm)
        for token in ('Version = "1.0.0"', 'SceneId = "scene_01"', "TotalFrames = 600", "TargetScoreGoal = 700"):
            if token not in text:
                errors.append(f"GameManager.cs missing {token}")
    sc = root / "casual_expert_game/Assets/Scripts/ScoreCounter.cs"
    if sc.is_file():
        text = _read(sc)
        for token in ("RunResult", "score", "time_ms", "version", "scene_id", "result"):
            if token not in text:
                errors.append(f"ScoreCounter.cs missing {token}")
    pv = root / "casual_expert_game/ProjectSettings/ProjectVersion.txt"
    if pv.is_file() and "2022.3" not in _read(pv):
        errors.append("ProjectVersion.txt does not pin Unity 2022.3")
    return errors


def check_trajectory(root: Path) -> List[str]:
    sessions = sorted((root / "trajectory").glob("session_*"))
    if not sessions:
        return ["no trajectory/session_* directory"]
    errors: List[str] = []
    for session_dir in sessions:
        for rel in TRAJECTORY_KEY_FILES:
            name = Path(rel).name
            if not (session_dir / name).is_file():
                errors.append(f"missing trajectory file: trajectory/{session_dir.name}/{name}")
        report = verify_session(session_dir.name, root=root, replay=True)
        if not report.ok:
            errors.extend(f"{session_dir.name}: {e}" for e in report.errors)
    return errors


def check_review(root: Path) -> List[str]:
    path = root / REVIEW_FILE
    if not path.is_file():
        return [f"missing review file: {REVIEW_FILE}"]
    errors: List[str] = []
    fields = parse_review(path)
    for key in REVIEW_REQUIRED_FIELDS:
        if key not in fields or not fields[key].strip():
            errors.append(f"review missing field: {key}")
    if fields.get("severity") and fields["severity"] not in ("low", "medium", "high"):
        errors.append(f"review severity invalid: {fields['severity']}")
    if fields.get("player_name") and "虚构" not in fields["player_name"]:
        errors.append("review player_name must be marked 虚构 (fictional)")
    frames = parse_evidence_frames(fields.get("evidence_frames", ""))
    if not frames:
        errors.append("review evidence_frames must contain at least one frame number")
    # 版本/场景/证据帧必须能定位到实际轨迹
    result_path = root / "trajectory/session_01/run_result.json"
    if result_path.is_file():
        result = json.loads(_read(result_path))
        if fields.get("version") != result.get("version"):
            errors.append(
                f"review version {fields.get('version')!r} != trajectory version {result.get('version')!r}"
            )
        if fields.get("scene_id") != result.get("scene_id"):
            errors.append(
                f"review scene_id {fields.get('scene_id')!r} != trajectory scene_id {result.get('scene_id')!r}"
            )
        total = int(result.get("total_frames", 0))
        for frame in frames:
            if not (0 <= frame < total):
                errors.append(f"review evidence frame {frame} out of range 0..{total - 1}")
    else:
        errors.append("cannot verify review version/scene: missing trajectory run_result.json")
    body = _read(path)
    if "## 玩家评价" not in body or "## 复现步骤" not in body:
        errors.append("review body must include 玩家评价 / 复现步骤 sections")
    return errors


def check_structure_doc(root: Path) -> List[str]:
    path = root / STRUCTURE_FILE
    if not path.is_file():
        return [f"missing structure doc: {STRUCTURE_FILE}"]
    text = _read(path)
    errors: List[str] = []
    for heading in ("目录树", "对齐规则", "字段", "版本与场景", "可供量"):
        if heading not in text:
            errors.append(f"STRUCTURE.md missing section/term: {heading}")
    # 覆盖全部交付物路径
    for token in ("casual_expert_game/", "trajectory/session_01/", "reviews/review_01.md", "SOURCES.md", "LICENSE.md"):
        if token not in text:
            errors.append(f"STRUCTURE.md missing deliverable path: {token}")
    m = re.search(r"可供量[：:]\s*(\d+)\s*套[（(]\s*(\d+)\s*条", text)
    if not m:
        errors.append("STRUCTURE.md missing parseable 可供量 line: 可供量：N 套（M 条完整一局...）")
    else:
        declared_sets, declared_sessions = int(m.group(1)), int(m.group(2))
        actual_sessions = sorted((root / "trajectory").glob("session_*"))
        actual_count = len(actual_sessions)
        if declared_sets != actual_count:
            errors.append(f"STRUCTURE 可供量 {declared_sets} 套 != actual sessions {actual_count}")
        if declared_sessions != actual_count:
            errors.append(f"STRUCTURE 可供量 {declared_sessions} 条 != actual sessions {actual_count}")
        sid_match = re.search(r"可供量[^\n]*?session_id=([a-z0-9_]+)", text)
        if not sid_match:
            errors.append("STRUCTURE 可供量 line missing session_id=<id>")
        else:
            sid = sid_match.group(1)
            declared_session_ids = {p.name for p in actual_sessions}
            if sid not in declared_session_ids:
                errors.append(f"STRUCTURE 可供量 session_id={sid} not found in trajectory/")
            result_path = root / "trajectory" / sid / "run_result.json"
            if result_path.is_file():
                result = json.loads(_read(result_path))
                frame_match = re.search(r"可供量[^\n]*?(\d+)\s*帧", text)
                if not frame_match:
                    errors.append("STRUCTURE 可供量 line missing <N> 帧")
                elif int(frame_match.group(1)) != int(result.get("total_frames", -1)):
                    errors.append(
                        f"STRUCTURE 可供量 帧数 {frame_match.group(1)} != run_result.total_frames {result.get('total_frames')}"
                    )
    return errors


def check_sources_license(root: Path) -> List[str]:
    errors: List[str] = []
    sources = root / SOURCES_FILE
    license_doc = root / LICENSE_FILE
    if not sources.is_file():
        errors.append(f"missing {SOURCES_FILE}")
    if not license_doc.is_file():
        errors.append(f"missing {LICENSE_FILE}")
    if sources.is_file():
        text = _read(sources)
        for token in SOURCE_COVERAGE_TOKENS:
            if token not in text:
                errors.append(f"SOURCES.md does not cover {token}")
        for phrase in ("允许训练", "允许改写", "自建"):
            if phrase not in text:
                errors.append(f"SOURCES.md missing declaration: {phrase}")
    if license_doc.is_file():
        text = _read(license_doc)
        for phrase in ("允许 AI 模型训练", "允许改写加工", "来源可追溯", "无真实生产数据", "无个人隐私"):
            if phrase not in text:
                errors.append(f"LICENSE.md missing declaration: {phrase}")
    return errors


def check_all(root: Optional[Path] = None) -> Dict[str, object]:
    root = Path(root) if root is not None else ROOT
    checks = [
        ("1/5 可运行工程", check_game_project(root)),
        ("2/5 轨迹三要素对齐", check_trajectory(root)),
        ("3/5 试玩评审定位版本场景", check_review(root)),
        ("4/5 结构说明与可供量", check_structure_doc(root)),
        ("5/5 来源与授权", check_sources_license(root)),
    ]
    results = [
        {"name": name, "ok": len(errs) == 0, "errors": errs}
        for name, errs in checks
    ]
    passed = sum(1 for r in results if r["ok"])
    return {"ok": passed == len(checks), "passed": passed, "total": len(checks), "checks": results}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="核对五项交付物与结构")
    parser.add_argument("--root", default=str(ROOT))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    summary = check_all(Path(args.root))
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        for item in summary["checks"]:
            flag = "ok" if item["ok"] else "FAIL"
            print(f"[{flag}] {item['name']}")
            for err in item["errors"]:
                print(f"    - {err}")
        status = "structure_ok" if summary["ok"] else "structure_fail"
        print(f"{status} {summary['passed']}/{summary['total']}")
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
