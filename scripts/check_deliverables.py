#!/usr/bin/env python3
"""仓库根目录入口：转发到 B3MobileTraces/scripts/check_deliverables.py。

用法：
    python3 scripts/check_deliverables.py --root B3MobileTraces/ --min-duration 90 --tolerance-ms 50
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "B3MobileTraces" / "scripts" / "check_deliverables.py"


def _load_target():
    spec = importlib.util.spec_from_file_location("b3_check_deliverables", TARGET)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载 {TARGET}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    sys.exit(_load_target().main())
