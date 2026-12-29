# 版本历史 · StarportWardens（b3_game_07644）

- 版本对应规则：场景名与版本号以本表为准；`play_traces/*/summary.json` 与 `play_reviews/*.md`
  中的 `scene` / `version` 字段必须能在下表中找到对应行。
- 版本号格式：`vMAJOR.MINOR.PATCH`；提交哈希取自当前交付仓库的历史提交。

## 版本表

| 版本 | 提交哈希 | 提交说明 | 对应场景 | 改动摘要 |
| --- | --- | --- | --- | --- |
| v0.1.0 | `f660398` | feat(game): 搭建 StarportWardens 基础循环与关卡 1 | `scene_01_tutorial` | 新增 GameLoop 固定步长循环、WaveSpawner 波次读取、GameConfig 配置加载、Packages/ProjectSettings；建立 `level_01_tutorial` 与 `scene_01_tutorial` |
| v0.2.0 | `96065b0` | feat(game): 补齐美术音效素材与关卡 2 | `scene_01_tutorial`, `scene_02_refinery` | 新增 13 个自制 PNG 素材、6 个自制 WAV 音效/BGM、`level_02_refinery` 与 `scene_02_refinery`、`design_draft.md` 三关卡难度曲线与逐波表 |
| v1.0.0 | `0000000` | release(game): 发布版三场景、轨迹与试玩评审 | `scene_01_tutorial`, `scene_02_refinery`, `scene_03_citadel` | 新增 `scene_03_citadel`/`level_03_citadel`、3 个预制体、EditorBuildSettings、三条游玩轨迹（trace_01/02/03）、两位试玩评审（reviewer_a/b）、MANIFEST/SOURCES 与确定性生成脚本 |

## 场景与版本映射（机器可校验）

| 场景名 | 首次引入版本 | 当前发布版本 | 场景文件 | 关卡配置 |
| --- | --- | --- | --- | --- |
| `scene_01_tutorial` | v0.1.0 | v1.0.0 | `game_project/Assets/Scenes/scene_01_tutorial.unity` | `game_project/Assets/Resources/Levels/level_01_tutorial.json` |
| `scene_02_refinery` | v0.2.0 | v1.0.0 | `game_project/Assets/Scenes/scene_02_refinery.unity` | `game_project/Assets/Resources/Levels/level_02_refinery.json` |
| `scene_03_citadel` | v1.0.0 | v1.0.0 | `game_project/Assets/Scenes/scene_03_citadel.unity` | `game_project/Assets/Resources/Levels/level_03_citadel.json` |
