# 来源与授权说明（SOURCES）

## 1. 合规声明

- 全部素材、代码、轨迹、截图与评审数据均为**虚构测试数据**，由本仓库脚本/手写原创生成；
- 不含真实生产数据、有效凭证、个人隐私，不含任何无权对外交付的第三方内容；
- 未使用任何第三方模型、字体、音效或美术素材；工程不依赖付费插件；
- 授权覆盖 AI 模型训练与评测，并允许改写加工（见下表「授权」列与根目录 `LICENSE`）。

## 2. 逐文件覆盖表

| 路径模式 | 内容 | 来源 | 许可证 / 授权 |
|---|---|---|---|
| `STRUCTURE.md` | 交付结构与格式说明 | 自编原创 | MIT（见 `LICENSE`），允许训练/评测/改写 |
| `SOURCES.md` | 来源与授权说明 | 自编原创 | MIT（见 `LICENSE`），允许训练/评测/改写 |
| `LICENSE` | 项目许可证（MIT） | 自编原创 | MIT，允许训练/评测/改写 |
| `project/cozy_stacker/**` | Unity 2022.3 工程源码、编辑器脚本、工程说明与 Python 无头参考运行时 | 自编原创；程序生成 | MIT（见 `LICENSE`），允许训练/评测/改写；无第三方运行库/美术素材 |
| `trajectory/verify.py` | 轨迹对齐校验脚本 | 自编原创 | MIT（见 `LICENSE`），允许训练/评测/改写 |
| `trajectory/cozy_stacker_trajectory.csv` | 900 帧虚构游玩轨迹（对帧表） | `project/cozy_stacker/Sim/headless_game.py` 程序生成 | MIT（见 `LICENSE`），允许训练/评测/改写 |
| `trajectory/engine.log` | 900 条虚构引擎采样日志 | `project/cozy_stacker/Sim/headless_game.py` 程序生成 | MIT（见 `LICENSE`），允许训练/评测/改写 |
| `trajectory/frames/*.png` | 900 张 480×270 程序化绘制截图 | `project/cozy_stacker/Sim/headless_game.py` 程序生成，无外部图像素材 | MIT（见 `LICENSE`），允许训练/评测/改写 |
| `review/playtest_scorecard.md` | 3 场景评分与 1 条 Bug 复现卡（虚构试玩数据） | 自编原创 | MIT（见 `LICENSE`），允许训练/评测/改写 |

覆盖范围 = `cozy_stacker_demo/` 下全部文件（900 张截图由 `trajectory/frames/*.png` 一行覆盖）。

## 3. 可追溯性

- 轨迹 CSV、`engine.log` 与全部截图可由同一条命令逐字节重新生成：
  `python3 project/cozy_stacker/Sim/headless_game.py --out-dir trajectory`
- 生成器版本与判定规则：`project/cozy_stacker/Sim/headless_game.py`（`VERSION = "0.1.2"`）；
  与 Unity 端 `LevelDefinition.cs` / `GameManager.cs` / `TrajectoryRecorder.cs` 对齐。
