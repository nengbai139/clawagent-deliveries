#!/usr/bin/env python3
"""Restore the 10-commit game history from game_history.bundle.

Examples:
  python3 scripts/restore_game_git.py --dest /tmp/b3-game-git
  python3 scripts/restore_game_git.py --in-place
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DELIVERABLE_ROOT = Path(__file__).resolve().parents[1]
BUNDLE = DELIVERABLE_ROOT / "game_history.bundle"
GAME_DIR = DELIVERABLE_ROOT / "game"


def clone_bundle(dest: Path) -> None:
    if not BUNDLE.is_file():
        raise SystemExit(f"bundle not found: {BUNDLE}")
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit(f"destination not empty: {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "clone", "-q", str(BUNDLE), str(dest)],
        check=True,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dest", help="clone the bundle into this directory")
    group.add_argument(
        "--in-place",
        action="store_true",
        help="create game/.git from the bundle (working tree must already match HEAD)",
    )
    args = parser.parse_args(argv)

    if args.dest:
        clone_bundle(Path(args.dest))
        print(f"restored game history to {args.dest}")
        print("run: git -C <dest> describe --tags")
        return 0

    if (GAME_DIR / ".git").exists():
        raise SystemExit("game/.git already exists; refusing to overwrite")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_repo = Path(tmp) / "game"
        clone_bundle(tmp_repo)
        shutil.move(str(tmp_repo / ".git"), str(GAME_DIR / ".git"))
    describe = subprocess.run(
        ["git", "-C", str(GAME_DIR), "describe", "--tags"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    print(f"created game/.git; git -C game describe --tags -> {describe}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
