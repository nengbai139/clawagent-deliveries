#!/usr/bin/env python3
"""兼容入口：等价于在仓库根目录执行 scripts/record_trajectory.py."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.record_trajectory import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
