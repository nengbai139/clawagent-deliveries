#!/usr/bin/env python3
"""录制一段「休闲小品·专家」游玩轨迹：画面帧 + 操作日志 + 结算.

输出到 ``trajectory/<session_id>/``：
- ``frame_%04d.png``（600 帧，1280×720）
- ``input_log.jsonl``（每帧一条 move，另有 tap；字段 frame,event,x,y）
- ``run_result.json``（session_id,score,time_ms,version,scene_id,result + 统计字段）

用法（仓库根目录）：
    python scripts/record_trajectory.py --session session_01 --seed 20261228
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
from casual_expert_game.engine.game import TOTAL_FRAMES  # noqa: E402


def record_session(
    session: str = "session_01",
    seed: int = 20261228,
    root: Path | None = None,
    render: bool = True,
    total_frames: int = TOTAL_FRAMES,
) -> tuple[list[dict], dict]:
    root = Path(root) if root is not None else ROOT
    out_dir = root / "trajectory" / session
    out_dir.mkdir(parents=True, exist_ok=True)
    events, result = play_session(
        seed=seed,
        session_id=session,
        total_frames=total_frames,
        render_dir=out_dir if render else None,
    )
    log_path = out_dir / "input_log.jsonl"
    with log_path.open("w", encoding="utf-8") as fh:
        for ev in events:
            fh.write(json.dumps(ev, ensure_ascii=False, separators=(",", ":")) + "\n")
    result_path = out_dir / "run_result.json"
    with result_path.open("w", encoding="utf-8") as fh:
        json.dump(result.to_dict(), fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return events, result.to_dict()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="录制游玩轨迹会话")
    parser.add_argument("--session", default="session_01")
    parser.add_argument("--seed", type=int, default=20261228)
    parser.add_argument("--root", default=str(ROOT), help="仓库根目录（输出到 root/trajectory/<session>）")
    parser.add_argument("--frames", type=int, default=TOTAL_FRAMES)
    parser.add_argument("--no-render", action="store_true", help="只写 input_log/run_result，不渲染 PNG（调试用）")
    args = parser.parse_args(argv)

    events, result = record_session(
        session=args.session,
        seed=args.seed,
        root=Path(args.root),
        render=not args.no_render,
        total_frames=args.frames,
    )
    taps = sum(1 for e in events if e["event"] == "tap")
    print(
        f"recorded session={args.session} frames={result['total_frames']} "
        f"events={len(events)} taps={taps} score={result['score']} result={result['result']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
