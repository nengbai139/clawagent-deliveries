# 遗迹守卫者（Relic Guardian）· 独立中型可运行游戏工程

订单 #16651 交付物：一套可运行的 Unity 2022.3 LTS 2D 平台跳跃工程，含源码、原创素材、
版本历史、设计草案、游玩轨迹 CSV、试玩评审表与逐文件来源授权说明。

- 技术栈：Unity 2022.3.20f1 LTS（C# 9 / 内置 2D 物理与 JSON 序列化）；校验器为 Python 3.10+ 标准库（无第三方依赖）。
- 数据来源：全部内容虚构原创；角色、关卡、对话、评审者（Player-A/B/C）均为虚构，不含真实个人数据、凭证或第三方受限素材。
- 可供量：标品 1 套 + 可衍生 3 套（合计 1+3），每套工期 2 天，含 1 轮修订。

## 目录结构与格式说明

```text
relic-guardian/
├── README.md                      # 本文件：结构/格式/启动/可供量/验证
├── LICENSE                        # MIT（原创代码与文档）
├── LICENSE.sources.md             # 逐文件来源、许可证、允许训练、允许改写
├── Design/draft.md                # 设计草案：玩法、关卡、范围边界
├── History/CHANGELOG.md           # 版本历史：v0.1.0..v0.6.0 共 6 个版本
├── Trajectories/
│   ├── session_01.csv             # 虚构试玩轨迹（v0.5.0，Level1/Level2）
│   ├── session_02.csv             # 虚构试玩轨迹（v0.5.0，Level3/Level4）
│   └── session_03.csv             # 虚构试玩轨迹（v0.6.0，Level4/Level5）
├── Reviews/review_log.md          # 试玩评审：每条带版本号+场景名
├── config/validation.json         # 校验器参数（路径/列名/阈值）
├── scripts/requirements.txt       # 校验器无第三方依赖说明
├── tools/generate_assets.py       # 原创素材确定性生成脚本
├── tools/generate_trajectories.py # 虚构轨迹确定性生成脚本
├── Builds/build_notes.md          # Windows 构建复现说明（未提交二进制）
└── UnityProject/
    ├── ProjectSettings/ProjectVersion.txt
    ├── Packages/manifest.json
    └── Assets/
        ├── Scripts/PlayerController.cs
        ├── Scripts/LevelManager.cs
        ├── Scripts/TrajectoryRecorder.cs
        ├── Scripts/GameConfig.cs
        ├── Editor/ValidateProject.cs
        ├── Editor/BuildScript.cs
        ├── Scenes/Level1_5.unity
        ├── Resources/game_config.json
        ├── Sprites/{player,tile_ground,relic,hazard,background}.png
        └── Audio/{jump,collect,hit}.wav
```

### 格式说明

- **轨迹 CSV**（`Trajectories/session_XX.csv`）：UTF-8 无 BOM，表头
  `timestamp_ms,frame_no,input_key,result,version,scene`。
  - `timestamp_ms`：Unix 毫秒，严格递增；`frame_no`：`Time.frameCount`，严格递增；
  - `input_key` ∈ `MoveLeft | MoveRight | Jump | Idle`（`Idle` 表示无按键，保证非空）；
  - `result` ∈ `success | fail | retry`（成功/失败/重试）；
  - `version` 对应 `History/CHANGELOG.md` 的版本；`scene` ∈ `Level1..Level5`。
  - **三要素对齐率** = 满足时间戳严格递增、帧号为正且递增、操作键非空的行数 / 总行数。
- **试玩评审表**（`Reviews/review_log.md`）：列 =
  `Bug 编号 | 评审者 | 版本 | 场景 | 问题描述 | 复现步骤 | 严重级别 | 状态`。
- **授权表**（`LICENSE.sources.md`）：列 =
  `文件 | 来源 | 许可证 | 允许训练 | 允许改写 | 备注`，逐文件登记 `relic-guardian/` 内全部文件。
- **玩法配置**（`UnityProject/Assets/Resources/game_config.json`）：`version / player / gameplay / recording / levels[]`。

## 场景索引

场景文件：`UnityProject/Assets/Scenes/Level1_5.unity`（一个场景内含 5 个关卡根节点，由 `LevelManager` 按 `id` 激活并生成平台/陷阱/遗物）。

| 场景根节点 | 名称 | 遗物目标 | 限时（秒） | 说明 |
|---|---|---|---|---|
| `Level1` | 遗迹入口 | 3 | 90 | 教学关，单个陷阱 |
| `Level2` | 苔藓回廊 | 4 | 105 | 阶梯平台，双陷阱 |
| `Level3` | 落石天井 | 4 | 120 | 长平台 + 高台，容错收窄 |
| `Level4` | 沉没祭坛 | 5 | 135 | 五个遗物错落分布，三陷阱 |
| `Level5` | 守卫者王座 | 5 | 150 | 终局关，双陷阱 |

## 启动步骤

### 环境与版本

- Unity Hub + **Unity 2022.3.20f1 LTS**（`ProjectSettings/ProjectVersion.txt` 已锁定 `2022.3`）；
- Python **3.10+**（仅校验器使用，标准库，无需 pip 安装任何包）；
- 无网络、无数据库、无账号、**无服务端口**（纯离线工程与 CLI 校验）。
- 本轮实测环境：Linux 6.8.0，Python 3.12.3，pytest 9.2.0（无 Unity Editor 安装，Unity 运行探测未执行）。

### 在 Unity 中运行（主验入口）

1. Unity Hub 打开 `relic-guardian/UnityProject/`；
2. 打开场景 `Assets/Scenes/Level1_5.unity`；
3. 点击 Play：`LevelManager` 自动创建相机与玩家并载入 `Level1`；
4. 操作：`A/D` 或方向键左右移动，`Space` 跳跃；收集全部遗物过关，碰到陷阱/坠落/超时则重试当前关卡；
5. 停止 Play 后，`Trajectories/session_XX.csv` 追加一份本次录制（`TrajectoryRecorder` 退出时刷盘）。

### 无 Unity 时的校验（CLI）

从仓库根目录执行：

```bash
python3 scripts/validate_deliverables.py --root relic-guardian
```

可选：装有 Unity 2022.3 时追加 batchmode 探测（编译脚本 + 打开场景 + 检查组件/配置/素材）：

```bash
python3 scripts/validate_deliverables.py --root relic-guardian \
  --unity-path "/path/to/Unity/Editor/Unity"
```

Windows 构建复现见 `Builds/build_notes.md`（本交付未提交预编译二进制，属投标 §3 兜底条款的偏差，源码为主验入口）。

## 参数与配置

参数分两处，均**无硬编码**，修改后无需改代码：

| 载体 | 参数 | 当前值（回滚值） | 生效方式 | 回滚方式 |
|---|---|---|---|---|
| `UnityProject/Assets/Resources/game_config.json → player` | `moveSpeed` / `jumpForce` / `groundCheckDistance` / `maxFallSpeed` | `8.0` / `14.0` / `0.12` / `20.0` | 改 JSON 保存 → Unity 自动重导入 → **重新进入 Play** 生效 | 改回表中值保存并重进 Play |
| `...game_config.json → gameplay` | `pickupRadius` / `deathY` / `cameraOrthographicSize` / `cameraFollowLerp` | `0.9` / `-6.0` / `6.0` / `0.15` | 同上 | 同上 |
| `...game_config.json → recording` | `trajectoryDir` / `flushEveryRows` / `maxSessionFiles` | `../../Trajectories` / `30` / `99` | 同上；`trajectoryDir` 相对 `Application.dataPath`（Editor 下即 `relic-guardian/Trajectories`） | 同上 |
| `...game_config.json → levels[]` | 5 关的平台/遗物/陷阱/限时 | 见 JSON | 同上 | 同上 |
| `config/validation.json` | 必需路径、列名、`min_rows`、`min_alignment_rate`、版本数等 | 见 JSON | 校验器下次运行生效（CLI `--config` 可覆盖） | 改回 JSON 值 |
| CLI / 环境变量 | `--root` / `--config` / `--unity-path`，对应 `RELIC_VALIDATE_ROOT` / `RELIC_CONFIG` / `RELIC_UNITY_PATH` | 默认 `relic-guardian` / `<root>/config/validation.json` / 空 | 每次调用生效 | 删除环境变量或省略参数 |

**无硬编码证明**：
- 代码 `PlayerController.cs` / `LevelManager.cs` 不出现 `moveSpeed=8`、`jumpForce=14` 等字面量，全部由 `GameConfig.Current` 从 JSON 读取（校验器 `unity_project` 检查配置默认值与脚本类存在）；
- 校验器源码通过 AST 扫描确认不含绝对路径字面量、不含 `shell=True`；阈值改动测试证明阈值确实来自 `config/validation.json`：
  见测试 `tests/relic_guardian/test_deliverables.py::test_no_hardcoded_absolute_paths_or_shell_in_validator`
  与 `tests/relic_guardian/test_deliverables.py::test_config_thresholds_are_not_hardcoded`。

## 可供量

**标品 1 套 + 可衍生同类独立中型工程 3 套（1+3），每套工期 2 天**，含 1 轮修订（仅限启动步骤、文件路径、授权表订正；不新增玩法、不更换引擎）。

## 来源与授权

- 逐文件登记见 `LICENSE.sources.md`（覆盖 `relic-guardian/` 全部文件，无遗漏）；
- 原创代码/文档/`.meta` 采用 MIT（见 `LICENSE`）；脚本生成的原创 PNG/WAV 素材与虚构轨迹采用 CC0-1.0；
- 全部条目 `允许训练=是`、`允许改写=是`，授权覆盖 AI 模型训练与评测及改写加工；
- 素材由 `tools/generate_assets.py` 固定算法生成，轨迹由 `tools/generate_trajectories.py` 固定种子生成，可重新生成逐字节比对；
- 无真实生产数据、无有效凭证、无个人隐私、无第三方受限素材。

## 验收标准逐条对应

| # | 验收标准 | 交付位置 | 自动测试 |
|---|---|---|---|
| 1 | 交付一套独立中型可运行游戏工程材料并附结构/格式说明 | `relic-guardian/README.md`「目录结构与格式说明」+ `Design/draft.md` + `History/CHANGELOG.md` + `UnityProject/` | `tests/relic_guardian/test_deliverables.py::test_std1_structure_and_format_documented` |
| 2a | 工程能运行 | `UnityProject/Assets/Scripts/{PlayerController,LevelManager,TrajectoryRecorder,GameConfig}.cs` + `Scenes/Level1_5.unity` + `Resources/game_config.json`；Unity 探测入口 `Editor/ValidateProject.cs` | `tests/relic_guardian/test_deliverables.py::test_std2_unity_project_runnable_static` |
| 2b | 轨迹三要素可对齐 | `Trajectories/session_01..03.csv`（`TrajectoryRecorder.cs` 输出格式） | `tests/relic_guardian/test_deliverables.py::test_std2_trajectory_three_elements_aligned` |
| 2c | 评审可定位到版本与场景 | `Reviews/review_log.md`（8 条覆盖 5 场景、2 版本） | `tests/relic_guardian/test_deliverables.py::test_std2_reviews_locatable_to_version_and_scene` |
| 3 | 写明可供量 | `relic-guardian/README.md`「可供量」（标品 1 套 + 3 套，1+3，2 天） | `tests/relic_guardian/test_deliverables.py::test_std3_supply_capacity_declared` |
| 4 | 附来源与授权说明 | `LICENSE.sources.md`（逐文件 + 允许训练/改写列）+ `LICENSE` | `tests/relic_guardian/test_deliverables.py::test_std4_sources_and_licenses_cover_all_files` |

## 验证

### 环境

- Linux 6.8.0-124-generic（x86_64）
- Python 3.12.3（`scripts/validate_deliverables.py` 仅标准库）
- pytest 9.2.0（跑 `tests/relic_guardian/`；未安装 Unity Editor）

### 校验器实测输出

在仓库根目录执行：

```bash
python3 scripts/validate_deliverables.py --root relic-guardian
```

原始输出：

```text
PASS structure_and_format (0.007s): required_paths=28/28 readme_markers=7/7 readme_chars=9998
PASS unity_project (0.007s): editor=2022.3.20f1 scene_roots=5/5 scripts=4/4 levels=5
PASS trajectory_alignment (0.007s): sessions=3 rows=132 aligned=132 alignment_rate=1.000 files={'session_01.csv': 40, 'session_02.csv': 46, 'session_03.csv': 46}
PASS review_locator (0.007s): rows=8 scenes=5/5 versions=2 (v0.5.0,v0.6.0)
PASS license_sources (0.007s): rows=48 files=48 covered=48/48 train_allowed=yes rewrite_allowed=yes
PASS supply_capacity (0.007s): patterns=4/4
PASS design_history (0.007s): design_chars=1664 design_markers=3/3 changelog_versions=6
SKIP unity_runtime (no --unity-path; set RELIC_UNITY_PATH to enable)
7 passed in 0.007s
```

（`readme_chars` 会随本 README 修改而变化；以实际运行输出为准。）

### pytest 实测输出

```bash
python3 -m pytest --confcutdir=tests/relic_guardian tests/relic_guardian -v
```

> `--confcutdir=tests/relic_guardian` 用于跳过仓库根目录下其他订单（#2968）的
> `tests/conftest.py`（它依赖本单不需要的 fastapi/fakeredis）。只跑本单时仅需 pytest。

原始输出（`-v` 逐项，略去平台/缓存头两行）：

```text
tests/relic_guardian/test_deliverables.py::test_std1_structure_and_format_documented PASSED [  6%]
tests/relic_guardian/test_deliverables.py::test_std2_unity_project_runnable_static PASSED [ 13%]
tests/relic_guardian/test_deliverables.py::test_std2_trajectory_three_elements_aligned PASSED [ 20%]
tests/relic_guardian/test_deliverables.py::test_std2_reviews_locatable_to_version_and_scene PASSED [ 26%]
tests/relic_guardian/test_deliverables.py::test_std3_supply_capacity_declared PASSED [ 33%]
tests/relic_guardian/test_deliverables.py::test_std4_sources_and_licenses_cover_all_files PASSED [ 40%]
tests/relic_guardian/test_deliverables.py::test_no_hardcoded_absolute_paths_or_shell_in_validator PASSED [ 46%]
tests/relic_guardian/test_deliverables.py::test_config_thresholds_are_not_hardcoded PASSED [ 53%]
tests/relic_guardian/test_deliverables.py::test_validator_detects_broken_trajectory_row PASSED [ 60%]
tests/relic_guardian/test_deliverables.py::test_validator_detects_missing_review_version PASSED [ 66%]
tests/relic_guardian/test_deliverables.py::test_validator_detects_missing_structure_file PASSED [ 73%]
tests/relic_guardian/test_deliverables.py::test_validator_detects_unlicensed_file PASSED [ 80%]
tests/relic_guardian/test_deliverables.py::test_validator_detects_disallowed_license PASSED [ 86%]
tests/relic_guardian/test_deliverables.py::test_validator_detects_wrong_player_default PASSED [ 93%]
tests/relic_guardian/test_deliverables.py::test_cli_exits_zero_and_prints_7_passed PASSED [100%]

15 passed in 0.19s
```

Unity Editor 运行时探测需安装 Unity 2022.3 后加 `--unity-path "/path/to/Unity/Editor/Unity"`，本机未安装故为 `SKIP unity_runtime`。
