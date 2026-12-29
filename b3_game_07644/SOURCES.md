# SOURCES · 订单 16656 · 来源与授权说明

## 1. 来源总则

- 本交付包 `b3_game_07644/` 内全部源码、美术、音频、关卡配置、场景、预制体、设计草案、版本历史、
  游玩轨迹与试玩评审均为**自制原创**；二进制素材与轨迹由仓库内确定性脚本
  `tools/generate_assets.py` 生成，不引用任何第三方图片、音频、字体或代码。
- 试玩评审员与试玩账号均为**虚构**（`R-A-017` / `R-B-042`），不含真实个人信息。
- 游玩轨迹为虚构测试数据，由固定种子脚本生成，不含真实生产数据、有效凭证或个人隐私。
- Unity 引擎本体不随包分发；评审者自行安装 Unity 2022.3 LTS。
  `Packages/manifest.json` 仅声明 Unity 官方内置/UPM 包（TextMeshPro 3.0.6、Test Framework 1.1.33、
  UnityEngine.UI/UGUI 等），遵循 Unity Companion License，未在仓库内再分发其源码或二进制。

## 2. 授权声明（AI 训练 / 评测 / 改写）

- 授权范围：本交付包内全部文件（源码、素材、配置、文档、轨迹、评审）均**允许用于 AI 模型训练与评测**，
  **并允许改写加工**（修改、截取、重排、翻译、再发布）。
- 源码许可证：**MIT-0 / MIT（自制原创）**；素材、数据、文档许可证：**CC0-1.0（公有领域奉献，自制原创）**。
- 授权期限：永久；授权地域：全球；无附加署名要求（CC0-1.0），MIT 代码保留版权与许可声明即可。

## 3. 逐文件来源与许可证

| 文件 | 格式 | 来源 | 许可证 | 训练/改写授权 |
| --- | --- | --- | --- | --- |
| `MANIFEST.md` | Markdown（UTF-8） | 自制原创（虚构交付文档） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `SOURCES.md` | Markdown（UTF-8） | 自制原创（虚构交付文档） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `design_draft.md` | Markdown（UTF-8） | 自制原创（虚构交付文档） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/base_core.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/base_core.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/enemy_boss.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/enemy_boss.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/enemy_brute.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/enemy_brute.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/enemy_drone.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/enemy_drone.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/enemy_raider.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/enemy_raider.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/enemy_scout.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/enemy_scout.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/tile_floor.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/tile_floor.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/tile_path.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/tile_path.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/tower_arc.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/tower_arc.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/tower_cryo.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/tower_cryo.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/tower_pulse.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/tower_pulse.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/tower_rail.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/tower_rail.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/ui_frame.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Art/ui_frame.png.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 程序化绘制） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Audio/bgm_main.wav` | WAV 音频（PCM 16-bit mono 8kHz） | 自制原创（tools/generate_assets.py 正弦合成） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Audio/bgm_main.wav.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 正弦合成） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Audio/sfx_build.wav` | WAV 音频（PCM 16-bit mono 8kHz） | 自制原创（tools/generate_assets.py 正弦合成） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Audio/sfx_build.wav.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 正弦合成） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Audio/sfx_defeat.wav` | WAV 音频（PCM 16-bit mono 8kHz） | 自制原创（tools/generate_assets.py 正弦合成） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Audio/sfx_defeat.wav.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 正弦合成） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Audio/sfx_hit.wav` | WAV 音频（PCM 16-bit mono 8kHz） | 自制原创（tools/generate_assets.py 正弦合成） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Audio/sfx_hit.wav.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 正弦合成） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Audio/sfx_pulse.wav` | WAV 音频（PCM 16-bit mono 8kHz） | 自制原创（tools/generate_assets.py 正弦合成） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Audio/sfx_pulse.wav.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 正弦合成） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Audio/sfx_wave_start.wav` | WAV 音频（PCM 16-bit mono 8kHz） | 自制原创（tools/generate_assets.py 正弦合成） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Audio/sfx_wave_start.wav.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 正弦合成） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Prefabs/EnemyScout.prefab` | Unity 预制体（YAML） | 自制原创（Unity 工程配置/场景/预制体/关卡 JSON） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Prefabs/EnemyScout.prefab.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 确定性 GUID） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Prefabs/ProjectilePulse.prefab` | Unity 预制体（YAML） | 自制原创（Unity 工程配置/场景/预制体/关卡 JSON） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Prefabs/ProjectilePulse.prefab.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 确定性 GUID） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Prefabs/TowerPulse.prefab` | Unity 预制体（YAML） | 自制原创（Unity 工程配置/场景/预制体/关卡 JSON） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Prefabs/TowerPulse.prefab.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 确定性 GUID） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Resources/Config/game_config.json` | JSON（UTF-8） | 自制原创（Unity 工程配置/场景/预制体/关卡 JSON） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Resources/Config/game_config.json.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 确定性 GUID） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Resources/Levels/level_01_tutorial.json` | JSON（UTF-8） | 自制原创（Unity 工程配置/场景/预制体/关卡 JSON） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Resources/Levels/level_01_tutorial.json.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 确定性 GUID） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Resources/Levels/level_02_refinery.json` | JSON（UTF-8） | 自制原创（Unity 工程配置/场景/预制体/关卡 JSON） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Resources/Levels/level_02_refinery.json.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 确定性 GUID） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Resources/Levels/level_03_citadel.json` | JSON（UTF-8） | 自制原创（Unity 工程配置/场景/预制体/关卡 JSON） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Resources/Levels/level_03_citadel.json.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 确定性 GUID） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scenes/scene_01_tutorial.unity` | Unity 场景（YAML） | 自制原创（Unity 工程配置/场景/预制体/关卡 JSON） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scenes/scene_01_tutorial.unity.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 确定性 GUID） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scenes/scene_02_refinery.unity` | Unity 场景（YAML） | 自制原创（Unity 工程配置/场景/预制体/关卡 JSON） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scenes/scene_02_refinery.unity.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 确定性 GUID） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scenes/scene_03_citadel.unity` | Unity 场景（YAML） | 自制原创（Unity 工程配置/场景/预制体/关卡 JSON） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scenes/scene_03_citadel.unity.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（tools/generate_assets.py 确定性 GUID） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scripts/GameConfig.cs` | C# 源码（UTF-8） | 自制原创（手写源码） | MIT | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scripts/GameConfig.cs.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（确定性元数据） | MIT | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scripts/GameLoop.cs` | C# 源码（UTF-8） | 自制原创（手写源码） | MIT | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scripts/GameLoop.cs.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（确定性元数据） | MIT | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scripts/InputRecorder.cs` | C# 源码（UTF-8） | 自制原创（手写源码） | MIT | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scripts/InputRecorder.cs.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（确定性元数据） | MIT | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scripts/ReplayValidator.cs` | C# 源码（UTF-8） | 自制原创（手写源码） | MIT | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scripts/ReplayValidator.cs.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（确定性元数据） | MIT | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scripts/SaveLoad.cs` | C# 源码（UTF-8） | 自制原创（手写源码） | MIT | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scripts/SaveLoad.cs.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（确定性元数据） | MIT | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scripts/TowerAI.cs` | C# 源码（UTF-8） | 自制原创（手写源码） | MIT | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scripts/TowerAI.cs.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（确定性元数据） | MIT | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scripts/UIManager.cs` | C# 源码（UTF-8） | 自制原创（手写源码） | MIT | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scripts/UIManager.cs.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（确定性元数据） | MIT | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scripts/WaveSpawner.cs` | C# 源码（UTF-8） | 自制原创（手写源码） | MIT | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Assets/Scripts/WaveSpawner.cs.meta` | Unity .meta（YAML，确定性 GUID） | 自制原创（确定性元数据） | MIT | 允许 AI 模型训练与评测及改写加工 |
| `game_project/Packages/manifest.json` | JSON（UTF-8） | 自制原创（Unity 工程配置/场景/预制体/关卡 JSON） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/ProjectSettings/EditorBuildSettings.asset` | 文件 | 自制原创（Unity 工程配置/场景/预制体/关卡 JSON） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/ProjectSettings/ProjectSettings.asset` | 文件 | 自制原创（Unity 工程配置/场景/预制体/关卡 JSON） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `game_project/ProjectSettings/ProjectVersion.txt` | 文本（UTF-8） | 自制原创（Unity 工程配置/场景/预制体/关卡 JSON） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_reviews/reviewer_a.md` | Markdown（UTF-8） | 自制原创（虚构交付文档） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_reviews/reviewer_b.md` | Markdown（UTF-8） | 自制原创（虚构交付文档） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0000.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0001.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0002.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0003.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0004.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0005.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0006.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0007.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0008.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0009.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0010.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0011.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0012.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0013.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0014.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0015.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0016.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0017.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/frames/frame_0018.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/input_log.csv` | CSV（UTF-8） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_01/summary.json` | JSON（UTF-8） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0000.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0001.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0002.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0003.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0004.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0005.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0006.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0007.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0008.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0009.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0010.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0011.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0012.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0013.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0014.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0015.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0016.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0017.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0018.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0019.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0020.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0021.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0022.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0023.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/frames/frame_0024.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/input_log.csv` | CSV（UTF-8） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_02/summary.json` | JSON（UTF-8） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0000.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0001.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0002.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0003.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0004.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0005.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0006.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0007.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0008.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0009.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0010.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0011.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0012.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0013.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0014.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0015.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0016.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0017.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0018.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0019.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/frames/frame_0020.png` | PNG 图像（RGB） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/input_log.csv` | CSV（UTF-8） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `play_traces/trace_03/summary.json` | JSON（UTF-8） | 自制原创（tools/generate_assets.py 确定性种子生成，全部虚构） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
| `tools/generate_assets.py` | Python 3 源码（stdlib） | 自制原创（手写源码） | MIT | 允许 AI 模型训练与评测及改写加工 |
| `version_history.md` | Markdown（UTF-8） | 自制原创（虚构交付文档） | CC0-1.0 | 允许 AI 模型训练与评测及改写加工 |
