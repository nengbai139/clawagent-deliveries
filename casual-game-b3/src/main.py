"""入口与 CLI 参数解析。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):  # 允许 python src/main.py 直接运行
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import renderer  # noqa: E402
from src.config import ConfigError, PROJECT_ROOT, load_settings  # noqa: E402
from src.evidence_writer import write_evidence  # noqa: E402
from src.game_scene import GameScene, ScenarioConfigError, ScenarioRun, load_scenarios  # noqa: E402
from src.version import VERSION  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="B3 可运行休闲三消小品（headless / Pygame）")
    parser.add_argument("--headless", action="store_true", help="无界面模式运行并录制轨迹")
    parser.add_argument("--scenario", default="all", help="场景名或 all（默认 all）")
    parser.add_argument("--evidence-out", default=None, help="轨迹/评审输出目录（默认 evidence/）")
    parser.add_argument("--list-scenarios", action="store_true", help="列出全部场景后退出")
    parser.add_argument("--version", action="version", version=f"casual-game-b3 {VERSION}")
    return parser


def _select_scenarios(scene: GameScene, scenario_arg: str) -> list[dict]:
    if scenario_arg == "all":
        return list(scene.scenarios)
    return [scene.get_scenario(scenario_arg)]


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        settings = load_settings()
        scenarios = load_scenarios()
    except (ConfigError, ScenarioConfigError) as exc:
        print(f"[config] 配置错误: {exc}", file=sys.stderr)
        return 2

    if args.list_scenarios:
        for scenario in scenarios:
            print(f"{scenario['name']}\t{scenario['title']}\tmax_moves={scenario['max_moves']}\ttarget_score={scenario['target_score']}")
        return 0

    scene = GameScene(settings, VERSION, scenarios)
    try:
        selected = _select_scenarios(scene, args.scenario)
    except ScenarioConfigError as exc:
        print(f"[scenario] {exc}", file=sys.stderr)
        return 2

    out_dir = Path(args.evidence_out).resolve() if args.evidence_out else settings.evidence_dir
    if not out_dir.is_absolute():
        out_dir = (PROJECT_ROOT / out_dir).resolve()

    errors = 0
    runs: list[ScenarioRun] = []
    use_interactive = (
        not args.headless and renderer.pygame_available() and renderer.display_available()
    )
    try:
        if use_interactive:
            runs = renderer.play_interactive(settings, VERSION, selected)
        else:
            if not args.headless:
                print("[renderer] 未检测到 pygame 或显示环境，回退 headless 模式。", file=sys.stderr)
            for scenario in selected:
                runs.append(scene.run_scenario(scenario))
    except Exception as exc:  # 保证错误计入本次运行汇总后返回非 0
        errors += 1
        print(f"[run] 运行失败: {exc}", file=sys.stderr)
        try:
            write_evidence(out_dir, VERSION, settings, runs, errors=errors)
        except Exception:
            pass
        return 1

    summary = write_evidence(out_dir, VERSION, settings, runs, errors=errors)
    print(
        f"B3 Match v{VERSION}: scenarios={summary['counts']['scenarios']} "
        f"frames={summary['total_frames']} moves={summary['total_moves']} "
        f"score={summary['total_score']} error_rate={summary['error_rate']} "
        f"p95_frame_ms={summary['frame_interval_p95_ms']:.1f} -> {out_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
