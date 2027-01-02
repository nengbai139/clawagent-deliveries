# 版本-场景-轨迹映射（TRACE_LABEL）

所有轨迹均来自工程版本 `1.0.0`（`game/ProjectSettings/ProjectSettings.asset`
的 `bundleVersion: 1.0.0`，运行时由 `Application.version` 写入 `result_XX.json`）。
评审文件的「版本号 / 场景名 / 轨迹」三行与本表逐行对应。

| 轨迹 | 版本号 | 场景名 | 时长(s) | 难度 | 场景代号 | 评审 |
|------|--------|--------|---------|------|----------|------|
| trace_01 | 1.0.0 | 矿车回廊 | 90.0 | 专家 | MinecartCorridor | reviews/review_01.md |
| trace_02 | 1.0.0 | 熔岩吊桥 | 90.0 | 专家 | LavaSuspensionBridge | reviews/review_02.md |
| trace_03 | 1.0.0 | 冰面回旋 | 90.0 | 专家 | IceSpiral | reviews/review_03.md |
| trace_04 | 1.0.0 | 齿轮高塔 | 90.0 | 专家 | GearTower | reviews/review_04.md |
| trace_05 | 1.0.0 | 暗涌水道 | 90.0 | 专家 | UndercurrentChannel | reviews/review_05.md |
| trace_06 | 1.0.0 | 风暴栈道 | 90.0 | 专家 | StormWalkway | reviews/review_06.md |
| trace_07 | 1.0.0 | 镜像迷宫 | 90.0 | 专家 | MirrorMaze | reviews/review_07.md |
| trace_08 | 1.0.0 | 沙丘滑降 | 90.0 | 专家 | DuneDescent | reviews/review_08.md |
| trace_09 | 1.0.0 | 磁暴广场 | 90.0 | 专家 | MagnetPlaza | reviews/review_09.md |
| trace_10 | 1.0.0 | 藤蔓深井 | 90.0 | 专家 | VineShaft | reviews/review_10.md |
| trace_11 | 1.0.0 | 钟摆大厅 | 90.0 | 专家 | PendulumHall | reviews/review_11.md |
| trace_12 | 1.0.0 | 星轨平台 | 90.0 | 专家 | StarlitPlatform | reviews/review_12.md |

## 关联规则

- 轨迹三件套：`traces/trace_XX.mp4`、`traces/inputs_XX.json`、`traces/result_XX.json`。
- 评审：`reviews/review_XX.md` 首部的 `版本号:` / `场景名:` / `轨迹:` 与本表同序号行一致。
- 工程复现：Unity 打开 `game/`，在 `SampleScene` 的 `GameRoot` 上设置
  `GameController.traceIndex` 与 `sceneEn`（见上表），运行 90 秒即可得到同版本、同场景的录制。
