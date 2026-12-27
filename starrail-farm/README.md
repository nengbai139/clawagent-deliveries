# 星轨农场（Starrail Farm）· 独立中型项目 · 可运行游戏工程

2D 模拟经营游戏工程（Godot 4.2 / GDScript），主题为「在虚构星轨农场里种植、收获、买卖与做任务」。
全部数据、素材与文本均为虚构原创，不含真实生产数据、有效凭证、个人隐私或第三方版权内容；
授权覆盖 AI 模型训练与改写加工（逐文件见 [`LICENSE.sources.md`](LICENSE.sources.md)）。

## 目录结构

```text
starrail-farm/
├── README.md                      # 本文件：结构/格式说明、启动步骤、可供量
├── LICENSE.sources.md             # 逐文件来源、许可证、可否训练、可否改写
├── Design/
│   └── draft.md                   # 设计草案（玩法、数据模型、范围边界）
├── History/
│   └── CHANGELOG.md               # 版本历史（5 个 tag：v0.1.0 ~ v1.0.0）
├── GodotProject/
│   ├── project.godot              # Godot 4.2 工程配置（主场景 res://Scenes/Main.tscn）
│   ├── Scenes/
│   │   ├── Main.tscn              # 主场景（GameState.gd）
│   │   ├── Farm.tscn              # 农场（PlayerController.gd / CropSystem.gd / TrajectoryRecorder.gd）
│   │   ├── Shop.tscn              # 商店（ShopSystem.gd）
│   │   ├── Quest.tscn             # 任务（QuestSystem.gd）
│   │   └── HUD.tscn               # 界面层
│   ├── Scripts/                   # 8 个 GDScript：GameState / PlayerController / CropSystem /
│   │                              #   Inventory / TrajectoryRecorder / SeedData / ShopSystem / QuestSystem
│   └── Assets/
│       ├── Sprites/               # 7 个原创 SVG + 2 个程序化 PNG
│       └── Audio/                 # 3 个自生成 WAV 音效
├── Trajectories/
│   ├── session_01.csv             # 农场种植-收获轨迹
│   ├── session_02.csv             # 商店买卖轨迹
│   └── session_03.csv             # 任务推进轨迹
└── Reviews/
    └── review_log.md              # 6 条试玩评审（挂版本号 + 场景名 + Bug 编号）
```

## 快速开始

### 环境要求

- Godot **4.2 stable**（标准版，无需账号、无需联网、无第三方插件/包）。
- Python **3.10+**（仅运行交付校验脚本与测试；只用标准库；本仓库测试用 pytest）。
- 无需数据库、Redis、外部 API 或任何环境变量；磁盘占用 < 10 MB。

### 在 Godot 4.2 中运行

1. 用 Godot 4.2 打开 `starrail-farm/GodotProject/project.godot`。
2. 按 **F5**（运行项目）⇒ 进入主场景 `res://Scenes/Main.tscn`，控制台打印
   `STARRAIL_FARM_READY scenes=5 seeds=3 scripts=8`。
3. 命令行无头自检（不需要显示器）：

```bash
godot --headless --path starrail-farm/GodotProject -- --smoke-test
```

自检覆盖 7 项：种子数据 3 条、作物状态机 planted→growing→harvested、
背包增删、商店买卖、任务 quest_done、4 个场景可实例化、轨迹录制器空字段保护与合法行写入；
全部通过时打印 `SMOKE_OK checks=7 scenes=5 scripts=8 gold=47` 并以退出码 0 结束。

### 交付校验脚本

```bash
python3 scripts/verify_delivery.py --root starrail-farm --godot <Godot 4.2 可执行文件>
```

- 传 `--godot`（或设置环境变量 `GODOT_BIN`）时：对该 Godot 可执行文件做 **3 次启动**，
  取进入 `Main.tscn` 且 `--smoke-test` 通过的耗时的**中位数**（ms）；任一次失败即判不通过。
- 不传 `--godot` 且未设置 `GODOT_BIN` 时：运行静态一致性预检（明确标注 `mode=static`）。
- 通过时打印 `DELIVERY_OK checks=7 passed=7 failed=0`，失败打印 `DELIVERY_FAIL` 与失败文件路径。

## 轨迹 CSV 列定义（4 列，固定表头）

| 列名 | 类型 | 含义 | 非空约束 |
|------|------|------|----------|
| `timestamp` | 秒（3 位小数，字符串） | 采样时刻，采样间隔 0.5s | 必须非空且严格递增 |
| `frame` | 整数 | `Engine.get_process_frames()` 画面帧号 | 必须非空且严格递增 |
| `action` | 枚举 | 最近一次有效输入键值动作：`move_left/move_right/move_up/move_down/interact/harvest/plant/shop/quest` 或 `idle` | 必须非空 |
| `result_status` | 枚举 | 结果状态：`idle/planted/growing/harvested/failed/bought/sold/quest_progress/quest_done/scene_*` | 必须非空 |

- 轨迹对齐率 = 时间戳严格递增且 `frame`、`action`、`result_status` 三列均非空的行数 / 总行数 × 100%。
- 3 份轨迹分别对应 3 类游玩：`session_01.csv`（农场种植-收获）、`session_02.csv`（商店买卖）、
  `session_03.csv`（任务推进）；每份 20 行数据 + 1 行表头。

## 评审对齐方式

- `Reviews/review_log.md` 为 Markdown 表：`Bug 编号 | 评审者 | 问题 | 复现步骤 | 版本号 | 场景名`。
- **版本号**必须取自 `History/CHANGELOG.md` 中出现的 tag（`v0.1.0`、`v0.2.0`、`v0.3.0`、`v0.4.0`、`v1.0.0`）。
- **场景名**必须取自 `GodotProject/Scenes/` 下的 `.tscn` 文件名（`Main`、`Farm`、`Shop`、`Quest`、`HUD`）。
- 评审可定位率 = 版本号与场景名均非空且都能在工程中查到的评审条数 / 总评审条数 × 100%。

## 可供量

- **可供量：1+3 套**。
  - 标品 **1 套**：本次交付的 `starrail-farm/` 全套材料（工程 + 3 份轨迹 + 6 条评审 + 设计草案 + 5 个版本 tag）。
  - 同结构可再造 **3 套**：可更换题材/素材/种子数据/轨迹与评审重新制作，每套另需约 **3.2 天**。
- 单套交付内容：1 个 Godot 4.2 可运行工程、5 个场景、8 个脚本、≥ 3 类游玩轨迹、≥ 6 条评审、逐文件授权表。

## 参数与配置载体

| 参数 | 载体（文件::常量） | 默认值（回滚值） | 生效方式 |
|------|-------------------|------------------|----------|
| 主场景 | `GodotProject/project.godot` → `application/run/main_scene` | `res://Scenes/Main.tscn` | 重新打开/运行工程生效 |
| 轨迹采样间隔 | `GodotProject/Scripts/TrajectoryRecorder.gd::SAMPLE_INTERVAL_SECONDS` | `0.5` 秒 | 重新运行工程生效 |
| 作物缺水失败阈值 | `GodotProject/Scripts/CropSystem.gd::WATER_LIMIT_SECONDS` | `30.0` 秒 | 重新运行工程生效 |
| 初始金币 | `GodotProject/Scripts/ShopSystem.gd::STARTING_GOLD` | `50` | 重新运行工程生效 |
| 背包堆叠上限 | `GodotProject/Scripts/Inventory.gd::MAX_STACK` | `99` | 重新运行工程生效 |
| 虚构种子表（3 条） | `GodotProject/Scripts/SeedData.gd::SEEDS` | 见文件内 3 条定义 | 重新运行工程生效 |
| 轨迹输出目录 | `TrajectoryRecorder.gd::start_session(output_dir)` 默认参数 | `user://trajectories` | 调用时传参覆盖 |
| Godot 可执行文件 | 校验脚本参数 `--godot` 或环境变量 `GODOT_BIN` | 无默认（未提供走静态预检） | 下次运行校验脚本生效 |

- 业务参数全部是**命名常量**（`const`），不在逻辑中散落魔法数；测试
  `tests/game/test_starrail_farm_delivery.py::test_parameters_are_named_constants_not_magic_numbers`
  逐项断言这些载体存在且取值等于上述回滚值。

## 资产与许可

- 全部素材为原创：SVG 手写、PNG 与 WAV 由 `scripts/generate_starrail_farm_assets.py` 确定性生成
  （同一脚本重复运行字节一致）；轨迹 CSV 同为虚构数据，由同一脚本生成。
- 逐文件来源、许可证、可否训练、可否改写见 [`LICENSE.sources.md`](LICENSE.sources.md)；
  全部条目均为「可否训练=允许」「可否改写=允许」。

## 版本历史

见 [`History/CHANGELOG.md`](History/CHANGELOG.md)：5 个 tag（`v0.1.0`、`v0.2.0`、`v0.3.0`、`v0.4.0`、`v1.0.0`）。
设计草案见 [`Design/draft.md`](Design/draft.md)。
