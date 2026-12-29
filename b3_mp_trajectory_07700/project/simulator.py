#!/usr/bin/env python3
"""模拟器入口包装：允许 ``python3 project/simulator.py`` 直接运行。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sim.run import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
