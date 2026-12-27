# 版本历史（CHANGELOG）

本工程从 v0.5.0 起进入试玩评审；v0.6.0 为本次交付版本。
版本号同时写入 `Trajectories/*.csv` 的 `version` 列与 `Reviews/review_log.md` 的 `版本` 列。

## v0.1.0 — 2026-11-18
- 初始化 Unity 2022.3 LTS 工程骨架（`UnityProject/ProjectSettings/ProjectVersion.txt`、`Packages/manifest.json`）。
- 建立目录约定：`Design/`、`History/`、`Trajectories/`、`Reviews/`、`UnityProject/Assets/`。
- 新增原创素材生成脚本 `tools/generate_assets.py` 与首批占位素材。

## v0.2.0 — 2026-11-20
- 实现 `PlayerController.cs`：水平移动、跳跃、落地检测（`BoxCastAll` 排除自身与 Trigger）。
- 实现 `LevelManager.cs` 基础循环：关卡根节点切换、遗物拾取、陷阱判定、死亡重试。
- 场景 `Assets/Scenes/Level1_5.unity` 建立 5 个关卡根节点 `Level1`..`Level5`。

## v0.3.0 — 2026-11-22
- 完成 `Level1`（遗迹入口）与 `Level2`（苔藓回廊）的关卡数据（平台 / 遗物 / 陷阱）。
- 加入相机跟随（`LateUpdate` 平滑跟随玩家）。
- 建立 `README.md` 初版：目录结构、启动步骤、场景索引。

## v0.4.0 — 2026-11-24
- 新增 `TrajectoryRecorder.cs`：逐帧写入 `timestamp_ms,frame_no,input_key,result,version,scene`，退出与按行数刷盘。
- 新增 `tools/generate_trajectories.py`，生成 3 份虚构试玩轨迹（`Trajectories/session_01..03.csv`）。
- 完成 `Level3`（落石天井）。

## v0.5.0 — 2026-11-26
- 完成 `Level4`（沉没祭坛）与陷阱碰撞盒对齐。
- 首轮试玩评审（Player-A / Player-B / Player-C），共登记 BUG-001..BUG-005，全部关联版本 `v0.5.0` 与场景。
- 建立 `LICENSE.sources.md`：逐文件登记来源、许可证、允许训练/改写。

## v0.6.0 — 2026-11-28
- 完成 `Level5`（守卫者王座），修复 BUG-005（Level5 根节点缺失）。
- 修复 BUG-002 空中连跳吞键、BUG-003 陷阱碰撞盒偏移、BUG-004 `Idle` 行 `result` 为空、BUG-007 超时未写 `fail`。
- 玩法数值全部外置到 `UnityProject/Assets/Resources/game_config.json` + `GameConfig.cs`，代码内不写死参数。
- 第二轮试玩评审登记 BUG-006..BUG-008；补齐 `config/validation.json` 与校验脚本说明。
