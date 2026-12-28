"""订单 19995 验收测试的零依赖运行器（不需要 pytest / 虚拟环境 / 网络）。

用法（仓库根目录）：
    python3 tests/wx_refactor_migration/run_acceptance.py

与 pytest 执行的是同一组 test_* 函数（本文件只按定义顺序逐个调用，
失败时打印 traceback 并以非 0 退出）。
"""

from __future__ import annotations

import importlib.util
import sys
import time
import traceback
from pathlib import Path

TEST_FILE = Path(__file__).resolve().with_name("test_acceptance.py")


def load_tests():
    spec = importlib.util.spec_from_file_location("order_19995_acceptance", TEST_FILE)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return [
        (name, value)
        for name, value in vars(module).items()
        if name.startswith("test_") and callable(value)
    ]


def main() -> int:
    tests = load_tests()
    failed = 0
    started = time.monotonic()
    for name, fn in tests:
        t0 = time.monotonic()
        try:
            fn()
        except Exception:
            failed += 1
            print(f"FAIL {name} ({time.monotonic() - t0:.2f}s)")
            traceback.print_exc()
        else:
            print(f"PASS {name} ({time.monotonic() - t0:.2f}s)")
    elapsed = time.monotonic() - started
    print(f"{len(tests) - failed} passed, {failed} failed in {elapsed:.2f}s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
