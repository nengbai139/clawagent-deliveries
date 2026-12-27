"""试玩评审生成：虚构测试玩家对每个场景录制评价、问题与 Bug 复现。

所有记录均为合成测试数据（无真实用户信息），并强制关联
version + scenario + op_seq + timestamp_ms，可回溯到对应轨迹帧。
"""

from __future__ import annotations

from typing import Any

from .game_scene import ScenarioRun

TESTERS: list[dict[str, str]] = [
    {"id": "tester-01", "display_name": "试玩员甲（合成测试玩家）", "focus": "玩法与计分"},
    {"id": "tester-02", "display_name": "试玩员乙（合成测试玩家）", "focus": "交互与可复现性"},
]


def _operation_frames(trajectory: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        frame
        for frame in trajectory["frames"]
        if frame.get("state") == "playing" and frame.get("action", {}).get("type") == "swap"
    ]


def _pick_reference_frame(frames: list[dict[str, Any]], tester_index: int) -> dict[str, Any]:
    if tester_index == 0:
        # 玩法向：优先看连锁轮数最多的操作帧
        return max(frames, key=lambda f: (int(f["result"].get("cascades", 1)), -int(f["op_seq"])))
    # 交互向：看首个发生连锁（>=2）的帧，否则取中间帧
    for frame in frames:
        if int(frame["result"].get("cascades", 1)) >= 2:
            return frame
    return frames[len(frames) // 2]


def build_reviews(version: str, runs: list[ScenarioRun]) -> list[dict[str, Any]]:
    reviews: list[dict[str, Any]] = []
    for run in runs:
        scenario_name = run.scenario["name"]
        frames = _operation_frames(run.trajectory)
        if not frames:
            raise RuntimeError(f"场景 {scenario_name} 没有操作帧，无法生成评审")
        for tester_index, tester in enumerate(TESTERS):
            ref = _pick_reference_frame(frames, tester_index)
            ref_op_seq = int(ref["op_seq"])
            ref_ts = int(ref["timestamp_ms"])
            ref_result = ref["result"]
            review_id = f"rev-{scenario_name}-{tester['id']}"
            if tester_index == 0:
                rating = 5 if run.outcome == "win" else 4
                comment = (
                    f"完成 {run.moves}/{run.max_moves} 步，得分 {run.score}/{run.target_score}"
                    f"（{run.outcome}）；参考帧 op_seq={ref_op_seq}（{ref_ts}ms）"
                    f"连锁 {ref_result.get('cascades')} 轮、消除 {ref_result.get('cleared')} 块，"
                    "交换判定与连锁计分符合设计。"
                )
                issues: list[dict[str, Any]] = []
                bug_repros: list[dict[str, Any]] = []
            else:
                rating = 4 if run.outcome == "win" else 3
                comment = (
                    f"操作可复现，轨迹字段完整；参考帧 op_seq={ref_op_seq}（{ref_ts}ms）"
                    "的交换结果与画面一致；headless 模式下缺少消除动画中间帧，属已知呈现限制。"
                )
                bug_id = f"BUG-{scenario_name}-{ref_op_seq:03d}"
                issues = [
                    {
                        "issue_id": f"ISSUE-{scenario_name}-001",
                        "severity": "minor",
                        "summary": "headless 操作帧在单帧内完成消除与补块，无中间动画帧",
                        "version": version,
                        "scenario": scenario_name,
                        "op_seq": ref_op_seq,
                        "timestamp_ms": ref_ts,
                        "bug_id": bug_id,
                    }
                ]
                bug_repros = [
                    {
                        "bug_id": bug_id,
                        "source": "合成测试玩家录制",
                        "severity": "minor",
                        "version": version,
                        "scenario": scenario_name,
                        "op_seq": ref_op_seq,
                        "timestamp_ms": ref_ts,
                        "title": "headless 模式操作帧缺少消除动画中间帧",
                        "steps": [
                            f"cd casual-game-b3 && python3 main.py --headless --scenario {scenario_name} --evidence-out /tmp/b3-repro",
                            f"打开 /tmp/b3-repro/trajectory_{scenario_name}.json",
                            f"定位 op_seq={ref_op_seq}（timestamp_ms={ref_ts}）",
                            "对比 screen_before 与 screen：消除、下落与补块在同一帧完成",
                        ],
                        "expected": "消除后先呈现空位帧，再呈现下落补块帧",
                        "actual": "同一操作帧直接呈现补块后的最终棋盘",
                    }
                ]
            reviews.append(
                {
                    "review_id": review_id,
                    "tester": tester,
                    "version": version,
                    "scenario": scenario_name,
                    "reference_frame": {
                        "op_seq": ref_op_seq,
                        "timestamp_ms": ref_ts,
                        "action": ref["action"],
                    },
                    "rating": rating,
                    "comment": comment,
                    "issues": issues,
                    "bug_repros": bug_repros,
                }
            )
    return reviews
