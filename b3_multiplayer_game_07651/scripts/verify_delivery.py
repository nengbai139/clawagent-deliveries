#!/usr/bin/env python3
"""Delivery self-check for order 16663 (B3 runnable multiplayer game project).

Usage:
  python3 scripts/verify_delivery.py --root . --godot /usr/local/bin/godot

Runs 8 core checks and prints "[PASS]"/"[FAIL]" per check, then "N passed".
If --godot points at an executable Godot 4.3 binary, an extra runtime check
starts the project in --mock-server mode; when the binary is absent the
runtime check prints [SKIP] and does not fail the run.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REQUIRED_FILES = [
    "TASK.md",
    "DISCLOSURE.md",
    "SOURCES.md",
    "LICENSE.md",
    "TRAJECTORY.md",
    "REVIEW_1.md",
    "REVIEW_2.md",
    "game_history.bundle",
    "scripts/verify_delivery.py",
    "scripts/restore_game_git.py",
    "game/project.godot",
    "game/main.tscn",
    "game/icon.svg",
    "game/scripts/config.gd",
    "game/scripts/server.gd",
    "game/scripts/player.gd",
    "game/scripts/matchmaker.gd",
    "game/scripts/ball.gd",
    "game/scripts/network_sync.gd",
    "game/assets/fonts/README.md",
    "game/assets/sprites/player.svg",
    "game/assets/sprites/ball.svg",
    "game/assets/sprites/arena.svg",
    "game/assets/audio/connect.wav",
    "game/assets/audio/bounce.wav",
    "game/assets/audio/score.wav",
    "game/drafts/DESIGN_V1.md",
    "game/drafts/DESIGN_V2.md",
] + [
    f"game/assets/screenshots/r{round_no}_00{i}.png"
    for round_no in (1, 2, 3)
    for i in (1, 2, 3)
]

SCRIPT_TOKENS = {
    "game/scripts/config.gd": [
        "DEFAULT_PORT := 7000",
        "DEFAULT_HOST := \"127.0.0.1\"",
        "DEFAULT_MAX_PLAYERS := 4",
        "DEFAULT_SYNC_HZ := 15",
        "DEFAULT_SYNC_MAX_ERROR_SECONDS := 0.1",
        "DEFAULT_CONNECT_TIMEOUT_SECONDS := 15.0",
        "OS.get_environment",
    ],
    "game/scripts/server.gd": [
        "ENetMultiplayerPeer",
        "peer_connected",
        "peer_disconnected",
        "--mock-server",
        "GameConfig.port()",
        "GameConfig.max_players()",
        "GameConfig.sync_hz()",
        "reject_join",
    ],
    "game/scripts/player.gd": [
        "GameConfig.sync_hz()",
        "GameConfig.connect_timeout_seconds()",
        "NetworkSync.interpolate",
        "state_reported",
    ],
    "game/scripts/matchmaker.gd": [
        "room_full",
        "GameConfig.max_players()",
    ],
    "game/scripts/ball.gd": [
        "bounce_from",
        "score_event",
        "timestamp",
    ],
    "game/scripts/network_sync.gd": [
        "accept_remote_state",
        "GameConfig.sync_max_error_seconds()",
    ],
}

HARDCODED_TOKENS = [
    (r"\b7000\b", "port 7000"),
    (r"\b127\.0\.0\.1\b", "host 127.0.0.1"),
    (r"\b0\.1\b", "sync error 0.1"),
    (r"\b15\.0\b", "connect timeout 15.0"),
    (r"\b420\.0\b", "ball speed 420.0"),
]


def strip_gd_comments(text: str) -> str:
    cleaned = []
    for line in text.splitlines():
        in_string = False
        quote = ""
        cut = len(line)
        for idx, ch in enumerate(line):
            if ch in ("'", '"'):
                if not in_string:
                    in_string = True
                    quote = ch
                elif quote == ch and (idx == 0 or line[idx - 1] != "\\"):
                    in_string = False
            elif ch == "#" and not in_string:
                cut = idx
                break
        cleaned.append(line[:cut])
    return "\n".join(cleaned)


def walk_files(root: Path) -> list[Path]:
    result = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(root).parts
        if any(part in {".git", "__pycache__", ".pytest_cache"} for part in rel_parts):
            continue
        result.append(path)
    return result


def check_tree_paths(root: Path) -> tuple[bool, str]:
    missing = []
    empty = []
    for rel in REQUIRED_FILES:
        path = root / rel
        if not path.is_file():
            missing.append(rel)
        elif path.stat().st_size == 0:
            empty.append(rel)
    if missing or empty:
        return False, f"missing={missing} empty={empty}"
    return True, f"{len(REQUIRED_FILES)} required paths present"


def check_project_structure(root: Path) -> tuple[bool, str]:
    project = (root / "game/project.godot").read_text(encoding="utf-8")
    scene = (root / "game/main.tscn").read_text(encoding="utf-8")
    problems = []
    for token in ('config_version=5', 'run/main_scene="res://main.tscn"', '"4.3"'):
        if token not in project:
            problems.append(f"project.godot missing {token}")
    if 'res://scripts/server.gd' not in scene:
        problems.append("main.tscn does not reference res://scripts/server.gd")
    for rel, tokens in SCRIPT_TOKENS.items():
        text = (root / rel).read_text(encoding="utf-8")
        for token in tokens:
            if token not in text:
                problems.append(f"{rel} missing {token}")

    # Config must be the only place holding tunable defaults / B3_* env reads.
    config_rel = "game/scripts/config.gd"
    for rel in SCRIPT_TOKENS:
        if rel == config_rel:
            continue
        code = strip_gd_comments((root / rel).read_text(encoding="utf-8"))
        if "B3_" in code or "OS.get_environment" in code:
            problems.append(f"{rel} reads env directly instead of GameConfig")
        if "DEFAULT_PORT" in code or "DEFAULT_SYNC_HZ" in code:
            problems.append(f"{rel} references DEFAULT_* outside config.gd")
        if "GameConfig." not in code:
            problems.append(f"{rel} does not use GameConfig")
        for pattern, label in HARDCODED_TOKENS:
            if re.search(pattern, code):
                problems.append(f"{rel} hardcodes {label}")
    if problems:
        return False, "; ".join(problems)
    return True, (
        f"{len(SCRIPT_TOKENS)} scripts satisfy contract; "
        "tunable defaults live only in game/scripts/config.gd"
    )


def check_bundle(root: Path) -> tuple[bool, str, str | None]:
    bundle = root / "game_history.bundle"
    with tempfile.TemporaryDirectory() as tmp:
        clone = Path(tmp) / "game"
        proc = subprocess.run(
            ["git", "clone", "-q", str(bundle), str(clone)],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            return False, f"git clone bundle failed: {proc.stderr.strip()}", None
        count = subprocess.run(
            ["git", "-C", str(clone), "rev-list", "--count", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        describe = subprocess.run(
            ["git", "-C", str(clone), "describe", "--tags"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        clone_files = {
            str(p.relative_to(clone)): p
            for p in clone.rglob("*")
            if p.is_file() and ".git" not in p.relative_to(clone).parts
        }
        game_files = {
            str(p.relative_to(root / "game")): p
            for p in (root / "game").rglob("*")
            if p.is_file() and ".git" not in p.relative_to(root / "game").parts
        }
        if set(clone_files) != set(game_files):
            return False, (
                f"bundle tree differs from game/: "
                f"only_bundle={sorted(set(clone_files) - set(game_files))} "
                f"only_game={sorted(set(game_files) - set(clone_files))}"
            ), None
        changed = [
            rel
            for rel in clone_files
            if clone_files[rel].read_bytes() != game_files[rel].read_bytes()
        ]
        if changed:
            return False, f"bundle content differs from game/: {changed}", None
        if count != "10":
            return False, f"expected 10 commits, got {count}", describe
        return True, f"commits={count} describe={describe} tree_matches_game=true", describe


def parse_trajectory(root: Path) -> tuple[bool, str, list[str], float]:
    text = (root / "TRAJECTORY.md").read_text(encoding="utf-8")
    sections = re.split(r"^## Round\s+", text, flags=re.MULTILINE)[1:]
    if len(sections) != 3:
        return False, f"expected 3 Round sections, got {len(sections)}", [], 0.0
    scenes: list[str] = []
    max_diff = 0.0
    rows_checked = 0
    problems = []
    for index, section in enumerate(sections, start=1):
        header = section.splitlines()[0]
        version_match = re.search(r"版本\s*:?\s*(v[\w.\-]+)", header)
        scene_match = re.search(r"场景\s*[:：]\s*(.+)$", header)
        if not version_match:
            problems.append(f"Round {index} missing version in header")
        if not scene_match:
            problems.append(f"Round {index} missing scene in header")
        else:
            scenes.append(scene_match.group(1).strip())
        round_rows = 0
        for line in section.splitlines():
            if not line.startswith("|"):
                continue
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if len(cells) < 6:
                continue
            if cells[0].startswith("画面时间戳") or set(cells[0]) <= set("-: "):
                continue
            try:
                frame_ts, op_ts, result_ts = (float(cells[0]), float(cells[1]), float(cells[2]))
            except ValueError:
                problems.append(f"Round {index} non-numeric timestamp row: {cells[:3]}")
                continue
            diffs = [
                abs(frame_ts - op_ts),
                abs(op_ts - result_ts),
                abs(frame_ts - result_ts),
            ]
            row_max = max(diffs)
            max_diff = max(max_diff, row_max)
            if row_max > 0.5 + 1e-9:
                problems.append(f"Round {index} alignment diff {row_max:.2f}s > 0.5s")
            shot = root / cells[3]
            if not shot.is_file():
                problems.append(f"Round {index} screenshot missing: {cells[3]}")
            elif shot.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
                problems.append(f"Round {index} screenshot not PNG: {cells[3]}")
            round_rows += 1
            rows_checked += 1
        if round_rows == 0:
            problems.append(f"Round {index} has no trajectory rows")
    if problems:
        return False, "; ".join(problems), scenes, max_diff
    return (
        True,
        f"rounds=3 rows={rows_checked} max_diff={max_diff:.2f}s <= 0.50s",
        scenes,
        max_diff,
    )


def check_disclosure(root: Path, bundle_count: str | None, trajectory_text: str) -> tuple[bool, str]:
    text = (root / "DISCLOSURE.md").read_text(encoding="utf-8")
    declared: dict[str, int] = {}
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 2:
            continue
        match = re.match(r"^(\d+)\s*(?:套|个|局|份)$", cells[1])
        if not match:
            continue
        label = cells[0]
        for key in ("版本提交", "工程", "轨迹", "评审", "草案"):
            if key in label:
                declared[key] = int(match.group(1))
                break
    actual = {
        "工程": len(list((root / "game").glob("project.godot"))),
        "版本提交": int(bundle_count) if bundle_count else 0,
        "轨迹": len(re.findall(r"^## Round\s+", trajectory_text, flags=re.MULTILINE)),
        "评审": len(list(root.glob("REVIEW_*.md"))),
        "草案": len(list((root / "game/drafts").glob("DESIGN_*.md"))),
    }
    problems = []
    for key in ("工程", "版本提交", "轨迹", "评审", "草案"):
        if key not in declared:
            problems.append(f"DISCLOSURE.md missing row for {key}")
        elif declared[key] != actual[key]:
            problems.append(f"{key}: declared={declared[key]} actual={actual[key]}")
    if problems:
        return False, "; ".join(problems)
    return True, (
        "工程=1 版本提交={} 轨迹={} 评审={} 草案={}".format(
            actual["版本提交"], actual["轨迹"], actual["评审"], actual["草案"]
        )
    )


def check_reviews(root: Path, describe: str | None, scenes: list[str]) -> tuple[bool, str]:
    if not describe:
        return False, "cannot resolve git describe from bundle"
    trajectory_text = (root / "TRAJECTORY.md").read_text(encoding="utf-8")
    problems = []
    for name in ("REVIEW_1.md", "REVIEW_2.md"):
        text = (root / name).read_text(encoding="utf-8")
        version_match = re.search(r"^-\s*版本\s*[:：]\s*(\S+)", text, flags=re.MULTILINE)
        scene_match = re.search(r"^-\s*场景\s*[:：]\s*(.+)$", text, flags=re.MULTILINE)
        if not version_match:
            problems.append(f"{name} missing 版本 header")
        elif version_match.group(1) != describe:
            problems.append(
                f"{name} version {version_match.group(1)} != git describe {describe}"
            )
        if not scene_match:
            problems.append(f"{name} missing 场景 header")
        else:
            scene = scene_match.group(1).strip()
            if scene not in scenes or scene not in trajectory_text:
                problems.append(f"{name} scene '{scene}' not found in TRAJECTORY rounds")
    if problems:
        return False, "; ".join(problems)
    return True, f"both reviews version={describe} and scenes match TRAJECTORY"


def check_sources(root: Path) -> tuple[bool, str]:
    text = (root / "SOURCES.md").read_text(encoding="utf-8")
    files = [p.relative_to(root).as_posix() for p in walk_files(root)]
    missing = [rel for rel in files if f"`{rel}`" not in text]
    if missing:
        return False, f"{len(missing)} files not listed in SOURCES.md: {missing}"
    if "自建" not in text and "虚构" not in text:
        return False, "SOURCES.md does not state self-made/fictional origin"
    return True, f"{len(files)} deliverable files covered by SOURCES.md"


def check_license(root: Path) -> tuple[bool, str]:
    text = (root / "LICENSE.md").read_text(encoding="utf-8")
    required = [
        "MIT",
        "CC BY 4.0",
        "AI",
        "训练",
        "评测",
        "改写",
        "虚构",
        "凭证",
        "隐私",
    ]
    missing = [token for token in required if token not in text]
    if missing:
        return False, f"LICENSE.md missing tokens: {missing}"
    return True, "MIT + CC BY 4.0 cover AI training/eval and derivative works; no real data/credentials/PII"


def check_privacy(root: Path) -> tuple[bool, str]:
    patterns = [
        (r"AKIA[0-9A-Z]{16}", "AWS access key"),
        (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "private key"),
        (r"\bsk-[A-Za-z0-9]{20,}\b", "sk- token"),
        (r"(?i)\b(?:password|passwd|secret)\s*[:=]\s*[\"']?[A-Za-z0-9_\-]{6,}", "credential assignment"),
        (r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "email address"),
        (r"(?<!\d)1[3-9]\d{9}(?!\d)", "mobile phone number"),
        (r"(?<!\d)\d{17}[\dXx](?!\d)", "national id number"),
    ]
    text_suffixes = {".md", ".py", ".gd", ".godot", ".tscn", ".svg", ".txt", ".cfg", ".ini"}
    hits = []
    for path in walk_files(root):
        if path.suffix not in text_suffixes:
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for pattern, label in patterns:
            if re.search(pattern, content):
                hits.append(f"{path.relative_to(root).as_posix()}: {label}")
    if hits:
        return False, f"sensitive pattern hits: {hits}"
    return True, "no credentials, private keys, emails, phone or ID numbers found"


def check_godot_runtime(root: Path, godot: str) -> tuple[str, str]:
    path = Path(godot)
    if not path.is_file() or not os.access(path, os.X_OK):
        return "SKIP", f"godot binary not found at {godot}"
    version = subprocess.run(
        [str(path), "--version"], capture_output=True, text=True, timeout=60
    )
    if not version.stdout.strip().startswith("4.3"):
        return "FAIL", f"expected Godot 4.3, got {version.stdout.strip()!r}"
    run = subprocess.run(
        [
            str(path),
            "--headless",
            "--path",
            str(root / "game"),
            "--quit-after",
            "900",
            "--",
            "--mock-server",
        ],
        capture_output=True,
        text=True,
        timeout=180,
    )
    output = (run.stdout or "") + (run.stderr or "")
    if run.returncode != 0:
        return "FAIL", f"mock server exited {run.returncode}: {output[-400:]}"
    if "mock_server_ok" not in output or "peer_connected" not in output:
        return "FAIL", f"missing expected log markers: {output[-400:]}"
    marker = [line for line in output.splitlines() if "mock_server_ok" in line]
    return "PASS", f"{version.stdout.strip()} {marker[-1].strip() if marker else ''}".strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="deliverable root directory")
    parser.add_argument(
        "--godot",
        default="/usr/local/bin/godot",
        help="path to Godot 4.3 binary (skipped if absent)",
    )
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()

    passed = 0
    failed = 0

    def report(name: str, ok: bool, detail: str) -> None:
        nonlocal passed, failed
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        if ok:
            passed += 1
        else:
            failed += 1

    ok, detail = check_tree_paths(root)
    report("tree_paths", ok, detail)

    ok, detail = check_project_structure(root)
    report("project_structure", ok, detail)

    ok_bundle, detail_bundle, describe = check_bundle(root)
    bundle_count = None
    match = re.search(r"commits=(\d+)", detail_bundle)
    if match:
        bundle_count = match.group(1)

    trajectory_text = (root / "TRAJECTORY.md").read_text(encoding="utf-8")
    ok_disc, detail_disc = check_disclosure(root, bundle_count, trajectory_text)
    report("disclosure_quantities", ok_disc, detail_disc)

    ok_traj, detail_traj, scenes, _ = parse_trajectory(root)
    report("trajectory_alignment", ok_traj, detail_traj)

    ok_rev, detail_rev = check_reviews(root, describe, scenes)
    if ok_bundle:
        report("review_version_matches_git", ok_rev, f"{detail_rev}; {detail_bundle}")
    else:
        report("review_version_matches_git", False, f"bundle: {detail_bundle}")

    ok_src, detail_src = check_sources(root)
    report("sources_coverage", ok_src, detail_src)

    ok_lic, detail_lic = check_license(root)
    report("license_rights", ok_lic, detail_lic)

    ok_priv, detail_priv = check_privacy(root)
    report("privacy_and_secrets", ok_priv, detail_priv)

    runtime_status, runtime_detail = check_godot_runtime(root, args.godot)
    if runtime_status == "PASS":
        print(f"[PASS] godot_runtime: {runtime_detail}")
    elif runtime_status == "SKIP":
        print(f"[SKIP] godot_runtime: {runtime_detail}")
    else:
        print(f"[FAIL] godot_runtime: {runtime_detail}")
        failed += 1

    if failed:
        print(f"{passed} passed, {failed} failed")
        return 1
    print(f"{passed} passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
