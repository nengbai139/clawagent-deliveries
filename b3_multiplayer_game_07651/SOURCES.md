# 来源清单（SOURCES）

本交付物全部内容均为**自建虚构**或由本地脚本生成；不含外部下载素材、不含第三方库代码、
不含真实生产数据、有效凭证或个人隐私。逐文件来源与许可证如下：

| 文件 | 来源 | 许可证 |
|---|---|---|
| `DISCLOSURE.md` | 自建文本 | CC BY 4.0 |
| `LICENSE.md` | 自建文本 | CC BY 4.0（本文件为许可声明） |
| `REVIEW_1.md` | 自建虚构试玩评价（合成数据） | CC BY 4.0 |
| `REVIEW_2.md` | 自建虚构试玩评价（合成数据） | CC BY 4.0 |
| `SOURCES.md` | 自建文本 | 本清单自身；CC BY 4.0 |
| `TASK.md` | 自建文本 | CC BY 4.0 |
| `TRAJECTORY.md` | 自建虚构记录（mock 模式回环生成） | CC BY 4.0 |
| `game/assets/audio/bounce.wav` | 自建虚构 WAV 音效（本地脚本正弦波合成） | CC BY 4.0 |
| `game/assets/audio/connect.wav` | 自建虚构 WAV 音效（本地脚本正弦波合成） | CC BY 4.0 |
| `game/assets/audio/score.wav` | 自建虚构 WAV 音效（本地脚本正弦波合成） | CC BY 4.0 |
| `game/assets/fonts/README.md` | 自建说明（使用 Godot 内置默认字体，无第三方字体） | CC BY 4.0 |
| `game/assets/screenshots/r1_001.png` | 自建虚构 PNG 截图（本地脚本按轨迹坐标渲染） | CC BY 4.0 |
| `game/assets/screenshots/r1_002.png` | 自建虚构 PNG 截图（本地脚本按轨迹坐标渲染） | CC BY 4.0 |
| `game/assets/screenshots/r1_003.png` | 自建虚构 PNG 截图（本地脚本按轨迹坐标渲染） | CC BY 4.0 |
| `game/assets/screenshots/r2_001.png` | 自建虚构 PNG 截图（本地脚本按轨迹坐标渲染） | CC BY 4.0 |
| `game/assets/screenshots/r2_002.png` | 自建虚构 PNG 截图（本地脚本按轨迹坐标渲染） | CC BY 4.0 |
| `game/assets/screenshots/r2_003.png` | 自建虚构 PNG 截图（本地脚本按轨迹坐标渲染） | CC BY 4.0 |
| `game/assets/screenshots/r3_001.png` | 自建虚构 PNG 截图（本地脚本按轨迹坐标渲染） | CC BY 4.0 |
| `game/assets/screenshots/r3_002.png` | 自建虚构 PNG 截图（本地脚本按轨迹坐标渲染） | CC BY 4.0 |
| `game/assets/screenshots/r3_003.png` | 自建虚构 PNG 截图（本地脚本按轨迹坐标渲染） | CC BY 4.0 |
| `game/assets/sprites/arena.svg` | 自建虚构 SVG 图形（手写矢量） | CC BY 4.0 |
| `game/assets/sprites/ball.svg` | 自建虚构 SVG 图形（手写矢量） | CC BY 4.0 |
| `game/assets/sprites/player.svg` | 自建虚构 SVG 图形（手写矢量） | CC BY 4.0 |
| `game/drafts/DESIGN_V1.md` | 自建设计草案文本 | CC BY 4.0 |
| `game/drafts/DESIGN_V2.md` | 自建设计草案文本 | CC BY 4.0 |
| `game/icon.svg` | 自建虚构 SVG 图形（手写矢量） | CC BY 4.0 |
| `game/main.tscn` | 自建 Godot 4.3 工程配置/场景（文本） | MIT |
| `game/project.godot` | 自建 Godot 4.3 工程配置/场景（文本） | MIT |
| `game/scripts/ball.gd` | 自建 GDScript 源码（Godot 4.3，无第三方库） | MIT |
| `game/scripts/config.gd` | 自建 GDScript 源码（Godot 4.3，无第三方库） | MIT |
| `game/scripts/matchmaker.gd` | 自建 GDScript 源码（Godot 4.3，无第三方库） | MIT |
| `game/scripts/network_sync.gd` | 自建 GDScript 源码（Godot 4.3，无第三方库） | MIT |
| `game/scripts/player.gd` | 自建 GDScript 源码（Godot 4.3，无第三方库） | MIT |
| `game/scripts/server.gd` | 自建 GDScript 源码（Godot 4.3，无第三方库） | MIT |
| `game_history.bundle` | 本地自建 git 仓库（10 个提交 + 标签 v0.1..v1.0）打包 | MIT（代码）+ CC BY 4.0（素材/文档） |
| `scripts/restore_game_git.py` | 自建 Python 脚本（无第三方依赖） | MIT |
| `scripts/verify_delivery.py` | 自建 Python 脚本（无第三方依赖） | MIT |

## 第三方组件

- Godot 4.3 引擎：MIT 许可（https://godotengine.org/license），由评审/使用者自行安装，
  **未随本交付物分发**。除引擎本体外无任何第三方依赖。
- Python 标准库：PSF 许可，用于 `scripts/verify_delivery.py` 与 `scripts/restore_game_git.py`。
