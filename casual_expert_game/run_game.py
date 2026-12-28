#!/usr/bin/env python3
"""星屑点击场 headless 运行入口（纯标准库，无 Unity 也可运行）.

用法（在仓库根目录执行）：
    python casual_expert_game/run_game.py --headless --seed 20261228
    python casual_expert_game/run_game.py --headless --seed 20261228 --json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from casual_expert_game.engine.autoplay import play_session  # noqa: E402
from casual_expert_game.engine.game import SCENE_ID, SCENE_NAME, VERSION  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="星屑点击场 headless 运行器")
    parser.add_argument("--seed", type=int, default=20261228, help="确定性随机种子")
    parser.add_argument("--session", default="session_01", help="会话 ID")
    parser.add_argument(
        "--render-dir",
        default=None,
        help="可选：同时渲染 600 帧 PNG 与 input_log.jsonl / run_result.json 到该目录",
    )
    parser.add_argument("--json", action="store_true", help="只输出 run_result JSON")
    parser.add_argument("--headless", action="store_true", help="无图形环境运行（默认即 headless）")
    args = parser.parse_args(argv)

    if args.render_dir:
        out = Path(args.render_dir)
        out.mkdir(parents=True, exist_ok=True)
        events, result = play_session(
            seed=args.seed, session_id=args.session, render_dir=out
        )
        with (out / "input_log.jsonl").open("w", encoding="utf-8") as fh:
            for ev in events:
                fh.write(json.dumps(ev, ensure_ascii=False, separators=(",", ":")) + "\n")
        with (out / "run_result.json").open("w", encoding="utf-8") as fh:
            json.dump(result.to_dict(), fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    else:
        events, result = play_session(seed=args.seed, session_id=args.session)

    if args.json or args.headless:
        if not args.render_dir:
            print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(f"rendered session={args.session} frames=600 events={len(events)}")
        return 0

    print(f"{SCENE_NAME} | version={VERSION} | scene_id={SCENE_ID}")
    print(f"result={result.result} score={result.score} lives_left={result.lives_left}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
