#!/usr/bin/env python3
"""Repo-root entry point forwarding to the order's self-check script.

Usage (from repository root):
  python3 scripts/verify_delivery.py --root ./b3_multiplayer_game_07651 --godot /usr/local/bin/godot
"""
import runpy
import sys
from pathlib import Path

TARGET = (
    Path(__file__).resolve().parents[1]
    / "b3_multiplayer_game_07651"
    / "scripts"
    / "verify_delivery.py"
)

if __name__ == "__main__":
    runpy.run_path(str(TARGET), run_name="__main__")
