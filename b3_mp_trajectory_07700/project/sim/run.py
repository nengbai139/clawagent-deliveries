"""模拟器命令行入口。

用法（在 ``b3_mp_trajectory_07700/`` 目录下）::

    python3 project/simulator.py
    python3 project/simulator.py --output-dir /tmp/b3_out --matches 2
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .config import DEFAULT_CONFIG_PATH, DEFAULT_OUTPUT_DIR, load_config
from .engine import run_simulation


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="B3 多人联机游玩轨迹模拟器")
    parser.add_argument(
        "--config",
        default=os.environ.get("B3_CONFIG") or str(DEFAULT_CONFIG_PATH),
        help="seed.json 配置文件路径",
    )
    parser.add_argument(
        "--output-dir",
        default=os.environ.get("B3_OUTPUT_DIR") or str(DEFAULT_OUTPUT_DIR),
        help="轨迹输出目录",
    )
    parser.add_argument("--matches", type=int, default=None, help="覆盖对局数")
    parser.add_argument("--seed", type=int, default=None, help="覆盖随机种子")
    parser.add_argument("--version", default=None, help="覆盖版本号")
    args = parser.parse_args(argv)

    env = dict(os.environ)
    if args.matches is not None:
        env["B3_MATCHES"] = str(args.matches)
    if args.seed is not None:
        env["B3_SEED"] = str(args.seed)
    if args.version is not None:
        env["B3_VERSION"] = args.version

    config = load_config(args.config, env=env)
    summary = run_simulation(config, Path(args.output_dir))
    print(
        "SIM_OK "
        f"matches={summary['matches']} "
        f"players_per_match={summary['players_per_match']} "
        f"scenes={summary['scenes']} "
        f"frames={summary['frames']} "
        f"inputs={summary['inputs']} "
        f"version={summary['version']} "
        f"seed={summary['seed']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
