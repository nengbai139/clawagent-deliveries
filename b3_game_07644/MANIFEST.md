# MANIFEST · 订单 16656 · B3 可运行游戏工程（StarportWardens v1.0.0）

- 交付包根目录：`b3_game_07644/`
- 项目：StarportWardens（星港守卫）· 自研科幻塔防 · 商业化上线项目 · 困难
- 引擎：Unity 2022.3.21f1 LTS（`game_project/ProjectSettings/ProjectVersion.txt`）
- 版本：v1.0.0（与 `version_history.md` 对齐）
- 数据性质：全部为虚构测试数据，无真实生产数据、无凭证、无个人隐私

## 1. 交付结构与格式说明

```text
b3_game_07644/
├── MANIFEST.md                  # 本清单（结构/格式/运行/可供量/全量文件表）
├── SOURCES.md                   # 逐文件来源、许可证、AI 训练与改写授权
├── design_draft.md              # 设计草案（玩法、失败条件、三关卡难度曲线与逐波表）
├── version_history.md           # 版本历史（版本、提交哈希、场景映射、改动摘要）
├── game_project/                # Unity 2022.3 LTS 工程
│   ├── Assets/Scripts/*.cs      # 8 个 C# 脚本（GameLoop/WaveSpawner/TowerAI/...）
│   ├── Assets/Art/*.png         # 13 个自制 PNG 素材
│   ├── Assets/Audio/*.wav       # 6 个自制 WAV 音频
│   ├── Assets/Scenes/*.unity    # 3 个可玩场景
│   ├── Assets/Prefabs/*.prefab  # 3 个预制体
│   ├── Assets/Resources/Levels/ # 3 份关卡 JSON 配置
│   ├── Assets/Resources/Config/ # game_config.json 全局参数
│   ├── Packages/manifest.json   # UPM 依赖清单
│   └── ProjectSettings/         # Unity 2022.3.21f1 工程设置
├── play_traces/
│   ├── trace_01/{frames/,input_log.csv,summary.json}  # scene_01_tutorial, v1.0.0, victory
│   ├── trace_02/{frames/,input_log.csv,summary.json}  # scene_02_refinery, v1.0.0, victory
│   └── trace_03/{frames/,input_log.csv,summary.json}  # scene_03_citadel, v1.0.0, defeat
├── play_reviews/
│   ├── reviewer_a.md            # 评审 A：scene_02_refinery, v1.0.0
│   └── reviewer_b.md            # 评审 B：scene_03_citadel, v1.0.0
└── tools/generate_assets.py     # 确定性生成脚本（素材/关卡/场景/轨迹，stdlib）
```

### 格式约定

| 类别 | 路径模式 | 格式 | 对齐/命名约定 |
| --- | --- | --- | --- |
| 游戏源码 | `game_project/Assets/Scripts/*.cs` | C#（Unity 2022.3，UTF-8） | 文件名=类名；命名空间 `StarportWardens` |
| 美术素材 | `game_project/Assets/Art/*.png` | PNG RGB（32×32，base 64×64） | 同名 `.png.meta` 固定 GUID |
| 音频素材 | `game_project/Assets/Audio/*.wav` | WAV PCM 16-bit mono 8kHz | BGM 2.0s，SFX 0.10–0.50s |
| 场景 | `game_project/Assets/Scenes/*.unity` | Unity YAML | 文件头注释 `# B3_GAME_SCENE scene=<名> version=v1.0.0 level=<关卡ID>` |
| 关卡配置 | `game_project/Assets/Resources/Levels/*.json` | JSON（UTF-8） | `level_id/scene/version/waves[]`，波次与 `design_draft.md` 一致 |
| 全局配置 | `game_project/Assets/Resources/Config/game_config.json` | JSON（UTF-8） | `fixed_timestep=0.02`，塔数值数组 `towers[]` |
| 轨迹输入 | `play_traces/trace_0n/input_log.csv` | CSV（UTF-8，LF） | 列=`timestamp_ms,frame,input_event,scene,version`，10 fps / 步长 100ms |
| 轨迹画面 | `play_traces/trace_0n/frames/frame_XXXX.png` | PNG RGB 128×72 | `frame_XXXX` 为截图序号；`summary.json.frames[]` 给出 `frame`(输入日志帧号)、`timestamp_ms`、`sha256` |
| 轨迹结果 | `play_traces/trace_0n/summary.json` | JSON（UTF-8） | `results[]` 每条含 `frame/timestamp_ms/event/detail`；`recording.measured_max_error_frames` 为实测最大对齐误差 |
| 试玩评审 | `play_reviews/reviewer_{a,b}.md` | Markdown（UTF-8） | 必含 `Version:`、`Scene:`、问题列表、Bug 复现步骤/预期/实际/复现结果 |

## 2. 场景、关卡与版本映射

| 场景名 | 关卡 ID | 场景文件 | 关卡配置 | 版本 | 波次 | 敌人总数 |
| --- | --- | --- | --- | --- | ---: | ---: |
| `scene_01_tutorial` | `level_01_tutorial` | `game_project/Assets/Scenes/scene_01_tutorial.unity` | `game_project/Assets/Resources/Levels/level_01_tutorial.json` | v1.0.0 | 8 | 71 |
| `scene_02_refinery` | `level_02_refinery` | `game_project/Assets/Scenes/scene_02_refinery.unity` | `game_project/Assets/Resources/Levels/level_02_refinery.json` | v1.0.0 | 12 | 165 |
| `scene_03_citadel` | `level_03_citadel` | `game_project/Assets/Scenes/scene_03_citadel.unity` | `game_project/Assets/Resources/Levels/level_03_citadel.json` | v1.0.0 | 15 | 313 |

## 3. 可运行步骤与命令

### 3.1 Unity 编辑器运行（主路径）

环境：Unity Hub + Unity **2022.3.21f1 LTS**（`--unity 2022.3` 前缀匹配），无需账号/外部服务。

1. Unity Hub → Add → 选择 `b3_game_07644/game_project`，用 Unity 2022.3.21f1 打开。
2. 打开 `Assets/Scenes/scene_01_tutorial.unity`（或 `scene_02_refinery` / `scene_03_citadel`），点击 Play。
3. GameRoot 已挂载 `GameLoop`、`WaveSpawner`、`TowerAI`、`UIManager`、`SaveLoad`、`InputRecorder`；
   `GameLoop.initialLevelId` 指向当前关卡（`level_01_tutorial` 等），按 Space 开始波次。
4. 轨迹录制：在场景中调用 `InputRecorder.Begin(...)` 与 `Complete(...)`，输出目录 `Application.persistentDataPath/traces/<trace_id>/`，
   格式与 `play_traces/trace_0n/` 完全一致；`ReplayValidator.ValidateAll(tracesRoot)` 回放并校验对齐误差 ≤1 帧。

### 3.2 离线校验（无需安装 Unity，Python 3.11+ 标准库）

```bash
python scripts/validate_delivery.py --root b3_game_07644 --unity 2022.3
# 输出末行：7 passed
python3 -m pytest -v tests/order_16656/test_b3_game_delivery.py
```

### 3.3 重新生成确定性素材/轨迹

```bash
python3 b3_game_07644/tools/generate_assets.py
```

脚本仅使用 Python 标准库，不读取外部网络或真实数据，重复运行输出字节一致。

## 4. 可供量

- 可供量：同类可运行游戏工程 **3 套**；每次交付 **1 套**（本单交付 1 套）。
- 交付单位：套；交付形式：源码/素材/版本历史/设计草案/游玩轨迹/试玩评审 ZIP 或仓库目录。
- 补充说明：可按同结构追加同类工程，单次交付固定 1 套，不混包。

## 5. 参数与配置载体（改在哪 / 怎么生效 / 怎么回滚）

| 参数 | 载体（文件 + 键） | 生效方式 | 回滚值 |
| --- | --- | --- | --- |
| 固定时间步长 | `game_project/Assets/Resources/Config/game_config.json` → `fixed_timestep` | 重新进入 Play（Awake 读取，无需重新编译/重启编辑器） | `0.02` |
| 每帧最大步数 | 同上 → `max_ticks_per_frame` | 同上 | `5` |
| 塔数值（造价/射程/伤害/攻速/优先级） | 同上 → `towers[]` | 同上 | 见 `design_draft.md` §5 表 |
| 轨迹输入采样率 | 同上 → `trace_input_fps` | 重新调用 `InputRecorder.Begin` | `10` |
| 截图间隔 | 同上 → `trace_screenshot_interval_frames` | 同上 | `20` |
| 对齐容差 | 同上 → `trace_alignment_tolerance_frames` | 重新运行 `ReplayValidator` / 校验脚本 | `1`（帧） |
| 三关卡波次/血量/金币/建造位 | `game_project/Assets/Resources/Levels/level_0{1,2,3}_*.json` | 重新进入 Play 或 `StartLevel()` | 见 `design_draft.md` §4/§7 表 |
| 校验器根目录/Unity 版本 | 命令行参数 `--root` / `--unity` | 每次运行生效 | `b3_game_07644` / `2022.3` |

无硬编码证明：C# 脚本只通过 `GameConfigLoader.Load()`（`Resources.Load<TextAsset>("Config/game_config")`）
与 `WaveSpawner.LoadLevel()`（`Resources.Load<TextAsset>("Levels/<id>")`）读取数值；
`game_config.json` 中塔数值（如 `cost=60/90/120/80`、`damage=12/9/46/6`、`range=3.5/3.0/5.5/2.75`）
和三关卡波次表均不在 `.cs` 中出现，由 `tests/order_16656/test_b3_game_delivery.py::test_gameplay_tunables_live_only_in_json_config` 扫描断言。

## 6. 文件清单（机器可校验）

| 路径 | 格式 | 说明 |
| --- | --- | --- |
| `MANIFEST.md` | Markdown（UTF-8） | 交付总清单：结构/格式说明、场景版本映射、运行步骤、可供量、全量文件表 |
| `SOURCES.md` | Markdown（UTF-8） | 来源与授权说明：逐文件来源、许可证、AI 训练/改写授权 |
| `design_draft.md` | Markdown（UTF-8） | 设计草案：玩法概念、失败条件、3 关卡难度曲线与逐波次表、塔配置 |
| `game_project/Assets/Art/base_core.png` | PNG 图像（RGB） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/base_core.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/enemy_boss.png` | PNG 图像（RGB） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/enemy_boss.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/enemy_brute.png` | PNG 图像（RGB） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/enemy_brute.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/enemy_drone.png` | PNG 图像（RGB） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/enemy_drone.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/enemy_raider.png` | PNG 图像（RGB） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/enemy_raider.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/enemy_scout.png` | PNG 图像（RGB） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/enemy_scout.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/tile_floor.png` | PNG 图像（RGB） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/tile_floor.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/tile_path.png` | PNG 图像（RGB） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/tile_path.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/tower_arc.png` | PNG 图像（RGB） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/tower_arc.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/tower_cryo.png` | PNG 图像（RGB） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/tower_cryo.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/tower_pulse.png` | PNG 图像（RGB） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/tower_pulse.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/tower_rail.png` | PNG 图像（RGB） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/tower_rail.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/ui_frame.png` | PNG 图像（RGB） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Art/ui_frame.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制美术素材（由 tools/generate_assets.py 确定性生成） |
| `game_project/Assets/Audio/bgm_main.wav` | WAV 音频（PCM 16-bit mono 8kHz） | 自制音效/BGM（由 tools/generate_assets.py 确定性合成） |
| `game_project/Assets/Audio/bgm_main.wav.meta` | Unity .meta（YAML，确定性 GUID） | 自制音效/BGM（由 tools/generate_assets.py 确定性合成） |
| `game_project/Assets/Audio/sfx_build.wav` | WAV 音频（PCM 16-bit mono 8kHz） | 自制音效/BGM（由 tools/generate_assets.py 确定性合成） |
| `game_project/Assets/Audio/sfx_build.wav.meta` | Unity .meta（YAML，确定性 GUID） | 自制音效/BGM（由 tools/generate_assets.py 确定性合成） |
| `game_project/Assets/Audio/sfx_defeat.wav` | WAV 音频（PCM 16-bit mono 8kHz） | 自制音效/BGM（由 tools/generate_assets.py 确定性合成） |
| `game_project/Assets/Audio/sfx_defeat.wav.meta` | Unity .meta（YAML，确定性 GUID） | 自制音效/BGM（由 tools/generate_assets.py 确定性合成） |
| `game_project/Assets/Audio/sfx_hit.wav` | WAV 音频（PCM 16-bit mono 8kHz） | 自制音效/BGM（由 tools/generate_assets.py 确定性合成） |
| `game_project/Assets/Audio/sfx_hit.wav.meta` | Unity .meta（YAML，确定性 GUID） | 自制音效/BGM（由 tools/generate_assets.py 确定性合成） |
| `game_project/Assets/Audio/sfx_pulse.wav` | WAV 音频（PCM 16-bit mono 8kHz） | 自制音效/BGM（由 tools/generate_assets.py 确定性合成） |
| `game_project/Assets/Audio/sfx_pulse.wav.meta` | Unity .meta（YAML，确定性 GUID） | 自制音效/BGM（由 tools/generate_assets.py 确定性合成） |
| `game_project/Assets/Audio/sfx_wave_start.wav` | WAV 音频（PCM 16-bit mono 8kHz） | 自制音效/BGM（由 tools/generate_assets.py 确定性合成） |
| `game_project/Assets/Audio/sfx_wave_start.wav.meta` | Unity .meta（YAML，确定性 GUID） | 自制音效/BGM（由 tools/generate_assets.py 确定性合成） |
| `game_project/Assets/Prefabs/EnemyScout.prefab` | Unity 预制体（YAML） | Unity 预制体（敌人/塔/投射物） |
| `game_project/Assets/Prefabs/EnemyScout.prefab.meta` | Unity .meta（YAML，确定性 GUID） | Unity 预制体（敌人/塔/投射物） |
| `game_project/Assets/Prefabs/ProjectilePulse.prefab` | Unity 预制体（YAML） | Unity 预制体（敌人/塔/投射物） |
| `game_project/Assets/Prefabs/ProjectilePulse.prefab.meta` | Unity .meta（YAML，确定性 GUID） | Unity 预制体（敌人/塔/投射物） |
| `game_project/Assets/Prefabs/TowerPulse.prefab` | Unity 预制体（YAML） | Unity 预制体（敌人/塔/投射物） |
| `game_project/Assets/Prefabs/TowerPulse.prefab.meta` | Unity .meta（YAML，确定性 GUID） | Unity 预制体（敌人/塔/投射物） |
| `game_project/Assets/Resources/Config/game_config.json` | JSON（UTF-8） | 全局参数配置 JSON（固定步长、塔数值、追踪采样与对齐容差） |
| `game_project/Assets/Resources/Config/game_config.json.meta` | Unity .meta（YAML，确定性 GUID） | Unity TextAsset 元数据 |
| `game_project/Assets/Resources/Levels/level_01_tutorial.json` | JSON（UTF-8） | 关卡配置 JSON（波次、敌人、基地血量、初始金币、建造位、路径长度） |
| `game_project/Assets/Resources/Levels/level_01_tutorial.json.meta` | Unity .meta（YAML，确定性 GUID） | 关卡配置 JSON（波次、敌人、基地血量、初始金币、建造位、路径长度） |
| `game_project/Assets/Resources/Levels/level_02_refinery.json` | JSON（UTF-8） | 关卡配置 JSON（波次、敌人、基地血量、初始金币、建造位、路径长度） |
| `game_project/Assets/Resources/Levels/level_02_refinery.json.meta` | Unity .meta（YAML，确定性 GUID） | 关卡配置 JSON（波次、敌人、基地血量、初始金币、建造位、路径长度） |
| `game_project/Assets/Resources/Levels/level_03_citadel.json` | JSON（UTF-8） | 关卡配置 JSON（波次、敌人、基地血量、初始金币、建造位、路径长度） |
| `game_project/Assets/Resources/Levels/level_03_citadel.json.meta` | Unity .meta（YAML，确定性 GUID） | 关卡配置 JSON（波次、敌人、基地血量、初始金币、建造位、路径长度） |
| `game_project/Assets/Scenes/scene_01_tutorial.unity` | Unity 场景（YAML） | Unity 场景 scene_01_tutorial（GameRoot 挂载 GameLoop/WaveSpawner/TowerAI/UIManager/SaveLoad/InputRecorder） |
| `game_project/Assets/Scenes/scene_01_tutorial.unity.meta` | Unity .meta（YAML，确定性 GUID） | 交付文件 |
| `game_project/Assets/Scenes/scene_02_refinery.unity` | Unity 场景（YAML） | Unity 场景 scene_02_refinery（GameRoot 挂载 GameLoop/WaveSpawner/TowerAI/UIManager/SaveLoad/InputRecorder） |
| `game_project/Assets/Scenes/scene_02_refinery.unity.meta` | Unity .meta（YAML，确定性 GUID） | 交付文件 |
| `game_project/Assets/Scenes/scene_03_citadel.unity` | Unity 场景（YAML） | Unity 场景 scene_03_citadel（GameRoot 挂载 GameLoop/WaveSpawner/TowerAI/UIManager/SaveLoad/InputRecorder） |
| `game_project/Assets/Scenes/scene_03_citadel.unity.meta` | Unity .meta（YAML，确定性 GUID） | 交付文件 |
| `game_project/Assets/Scripts/GameConfig.cs` | C# 源码（UTF-8） | 配置模型与加载器：从 Resources/Config/game_config.json 读取参数 |
| `game_project/Assets/Scripts/GameConfig.cs.meta` | Unity .meta（YAML，确定性 GUID） | Unity 脚本元数据（GUID 与场景引用一致） |
| `game_project/Assets/Scripts/GameLoop.cs` | C# 源码（UTF-8） | 塔防主循环与状态机：固定步长 Tick、敌人推进、失败/胜利判定（BaseHp<=0） |
| `game_project/Assets/Scripts/GameLoop.cs.meta` | Unity .meta（YAML，确定性 GUID） | Unity 脚本元数据（GUID 与场景引用一致） |
| `game_project/Assets/Scripts/InputRecorder.cs` | C# 源码（UTF-8） | 游玩轨迹记录：每帧写 input_log.csv，按间隔导出 frames 与 summary.json |
| `game_project/Assets/Scripts/InputRecorder.cs.meta` | Unity .meta（YAML，确定性 GUID） | Unity 脚本元数据（GUID 与场景引用一致） |
| `game_project/Assets/Scripts/ReplayValidator.cs` | C# 源码（UTF-8） | 轨迹对齐校验：画面/操作/结果误差 <= tolerance_frames（默认 1 帧） |
| `game_project/Assets/Scripts/ReplayValidator.cs.meta` | Unity .meta（YAML，确定性 GUID） | Unity 脚本元数据（GUID 与场景引用一致） |
| `game_project/Assets/Scripts/SaveLoad.cs` | C# 源码（UTF-8） | 存档读写：JSON 序列化到 persistentDataPath 并恢复关卡进度 |
| `game_project/Assets/Scripts/SaveLoad.cs.meta` | Unity .meta（YAML，确定性 GUID） | Unity 脚本元数据（GUID 与场景引用一致） |
| `game_project/Assets/Scripts/TowerAI.cs` | C# 源码（UTF-8） | 塔攻击逻辑：射程/优先级选敌、链击、升级，参数来自配置 |
| `game_project/Assets/Scripts/TowerAI.cs.meta` | Unity .meta（YAML，确定性 GUID） | Unity 脚本元数据（GUID 与场景引用一致） |
| `game_project/Assets/Scripts/UIManager.cs` | C# 源码（UTF-8） | 界面显示与交互：血量/波次/金币文本刷新、建造与升级按钮 |
| `game_project/Assets/Scripts/UIManager.cs.meta` | Unity .meta（YAML，确定性 GUID） | Unity 脚本元数据（GUID 与场景引用一致） |
| `game_project/Assets/Scripts/WaveSpawner.cs` | C# 源码（UTF-8） | 波次生成与关卡加载：从 Resources/Levels/<level_id>.json 读取三关卡 |
| `game_project/Assets/Scripts/WaveSpawner.cs.meta` | Unity .meta（YAML，确定性 GUID） | Unity 脚本元数据（GUID 与场景引用一致） |
| `game_project/Packages/manifest.json` | JSON（UTF-8） | UPM 依赖清单（TextMeshPro 3.0.6 / Test Framework 1.1.33 等） |
| `game_project/ProjectSettings/EditorBuildSettings.asset` | 文件 | Build Settings 场景列表（三个场景按顺序加入构建） |
| `game_project/ProjectSettings/ProjectSettings.asset` | 文件 | PlayerSettings：产品名 StarportWardens、版本 1.0.0 |
| `game_project/ProjectSettings/ProjectVersion.txt` | 文本（UTF-8） | Unity 编辑器版本：2022.3.21f1（LTS） |
| `play_reviews/reviewer_a.md` | Markdown（UTF-8） | 试玩评审 A：版本与场景、玩家评价、问题列表、Bug 复现步骤 |
| `play_reviews/reviewer_b.md` | Markdown（UTF-8） | 试玩评审 B：版本与场景、玩家评价、问题列表、Bug 复现步骤 |
| `play_traces/trace_01/frames/frame_0000.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/frames/frame_0001.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/frames/frame_0002.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/frames/frame_0003.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/frames/frame_0004.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/frames/frame_0005.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/frames/frame_0006.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/frames/frame_0007.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/frames/frame_0008.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/frames/frame_0009.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/frames/frame_0010.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/frames/frame_0011.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/frames/frame_0012.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/frames/frame_0013.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/frames/frame_0014.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/frames/frame_0015.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/frames/frame_0016.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/frames/frame_0017.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/frames/frame_0018.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_01/input_log.csv` | CSV（UTF-8） | 游玩轨迹输入日志：列=timestamp_ms,frame,input_event,scene,version（10 fps，步长 100ms） |
| `play_traces/trace_01/summary.json` | JSON（UTF-8） | 游玩轨迹汇总：对齐误差、结果指标、画面帧 sha256 索引、结果事件 |
| `play_traces/trace_02/frames/frame_0000.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0001.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0002.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0003.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0004.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0005.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0006.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0007.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0008.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0009.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0010.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0011.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0012.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0013.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0014.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0015.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0016.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0017.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0018.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0019.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0020.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0021.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0022.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0023.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/frames/frame_0024.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_02/input_log.csv` | CSV（UTF-8） | 游玩轨迹输入日志：列=timestamp_ms,frame,input_event,scene,version（10 fps，步长 100ms） |
| `play_traces/trace_02/summary.json` | JSON（UTF-8） | 游玩轨迹汇总：对齐误差、结果指标、画面帧 sha256 索引、结果事件 |
| `play_traces/trace_03/frames/frame_0000.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0001.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0002.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0003.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0004.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0005.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0006.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0007.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0008.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0009.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0010.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0011.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0012.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0013.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0014.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0015.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0016.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0017.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0018.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0019.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/frames/frame_0020.png` | PNG 图像（RGB） | 游玩轨迹画面帧（PNG，按 summary.json 的 frame 字段与输入日志对齐） |
| `play_traces/trace_03/input_log.csv` | CSV（UTF-8） | 游玩轨迹输入日志：列=timestamp_ms,frame,input_event,scene,version（10 fps，步长 100ms） |
| `play_traces/trace_03/summary.json` | JSON（UTF-8） | 游玩轨迹汇总：对齐误差、结果指标、画面帧 sha256 索引、结果事件 |
| `tools/generate_assets.py` | Python 3 源码（stdlib） | 确定性生成脚本：美术/音频/关卡/场景/预制体/设计草案/三条轨迹（stdlib） |
| `version_history.md` | Markdown（UTF-8） | 版本历史：版本号、提交哈希、提交说明、对应场景与改动摘要 |
