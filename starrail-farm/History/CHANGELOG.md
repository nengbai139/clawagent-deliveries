# 版本历史（CHANGELOG）

本工程共 5 个版本 tag，评审记录中的版本号均取自下表。

## [v1.0.0] - 2026-12-20

- 新增 `GameState.gd` 无头自检 `-- --smoke-test`（7 项：种子/作物/背包/商店/任务/场景/轨迹录制器）。
- 新增 `scripts/verify_delivery.py` 交付校验（7 项检查，冷启动 3 次取中位数）。
- 补齐逐文件授权表 `LICENSE.sources.md` 与可供量说明。
- 修复：无头启动未打印就绪行导致自动化等待超时（Bug-006）。

## [v0.4.0] - 2026-12-18

- 新增 `HUD.tscn` 与 `Assets/Sprites/ui_panel.svg`，显示金币与背包数量。
- 新增 `Assets/Audio/quest_done.wav`、`buy.wav` 音效。
- 修复：场景切换后 HUD 数值不同步（Bug-005）。

## [v0.3.0] - 2026-12-15

- 新增 `QuestSystem.gd` 与 `Quest.tscn`，支持任务进度累计与 `quest_done` 状态。
- 新增轨迹 `session_03.csv`（任务推进）。
- 修复：任务进度达标仍显示进行中（Bug-003）。
- 修复：连续按 E 交互重复弹提示（Bug-004）。

## [v0.2.0] - 2026-12-12

- 新增 `ShopSystem.gd`、`Shop.tscn`、`Assets/Sprites/seed_star_wheat.svg`。
- 新增轨迹 `session_02.csv`（商店买卖）与 `buy.wav`。
- 修复：买入成功后余额未立即刷新（Bug-002）。

## [v0.1.0] - 2026-12-10

- 首个可运行版本：`Main.tscn`、`Farm.tscn`、`PlayerController.gd`、`CropSystem.gd`、
  `Inventory.gd`、`TrajectoryRecorder.gd`、`SeedData.gd`。
- 新增轨迹 `session_01.csv`（农场种植-收获）与 `harvest.wav`。
- 已知问题：农场可种植格未高亮（Bug-001，已在后续版本讨论）。
