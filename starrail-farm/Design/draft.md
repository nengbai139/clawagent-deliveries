# 星轨农场 · 设计草案（v1.0.0）

## 1. 选题一句话

在虚构星轨农场里完成「播种 → 生长 → 收获 → 商店买卖 → 任务达成」的 2D 模拟经营闭环，
用于游戏类评测素材（可运行工程 + 游玩轨迹 + 试玩评审）。

## 2. 范围边界

- 做：2D 单机、5 个场景（Main / Farm / Shop / Quest / HUD）、8 个 GDScript 脚本、3 类游玩轨迹、6 条评审。
- 不做：3D、联机、内购、账号系统、外部 API、数据库、真实生产数据。
- 全部数据虚构：种子名后缀「（虚构）」，数据由 `SeedData.gd` 在内存中生成，不读文件、不联网。

## 3. 核心循环

```text
Main --switch_scene--> Farm --plant--> planted --advance--> growing --advance--> harvested --harvest--> Inventory
                                                                                      |
                                                                                      v
                                                              Shop (buy/sell) <--> gold
                                                                                      |
                                                                                      v
                                                              Quest (record_progress) --> quest_done
```

## 4. 数据模型（Godot 内存字典）

| 对象 | 字段 | 文件 |
|------|------|------|
| 种子定义 | `name, grow_seconds, yield, buy_price, sell_price` | `Scripts/SeedData.gd::SEEDS`（3 条） |
| 地块状态 | `seed_id, elapsed, grow_seconds, status` | `Scripts/CropSystem.gd::plots` |
| 背包 | `items: {item_id: count}`，上限 `MAX_STACK=99` | `Scripts/Inventory.gd` |
| 商店 | `gold`（初始 50） | `Scripts/ShopSystem.gd` |
| 任务 | `QUESTS`（2 条），`progress` / `completed` | `Scripts/QuestSystem.gd` |
| 轨迹 | `timestamp, frame, action, result_status` | `Scripts/TrajectoryRecorder.gd` |

## 5. 轨迹录制设计

- `TrajectoryRecorder._process(delta)` 每 `SAMPLE_INTERVAL_SECONDS = 0.5` 秒采样一次。
- 四个字段：`timestamp`（`Time.get_ticks_msec()/1000`，3 位小数）、`frame`（`Engine.get_process_frames()`）、
  `action`（`current_action`，仅有效按键由 `PlayerController.handle_action` 写入）、`result_status`。
- 写入前校验四列非空且 `result_status ∈ ALLOWED_RESULT_STATUS`；不合法则跳过该帧并置 `last_write_failed = true`。
- `FileAccess` 追加写入：已有文件 `FileAccess.READ_WRITE` + `seek_end()` 续写，空文件/新文件补表头
  `timestamp,frame,action,result_status`。

## 6. 评审与版本

- 版本历史固定 5 个 tag：`v0.1.0`（初版）→ `v0.2.0`（商店）→ `v0.3.0`（任务）→ `v0.4.0`（HUD）→ `v1.0.0`（无头自检）。
- 6 条试玩评审均记录评审者（虚构玩家）、问题、复现步骤、版本号、场景名、Bug 编号，可逐条回到对应版本与场景复现。

## 7. 技术选择

- 引擎：Godot 4.2 stable，GDScript 4，`gl_compatibility` 渲染后端。
- 校验：Python 3.10+ 标准库脚本 `scripts/verify_delivery.py`（7 项检查）+ pytest 测试。
- 无外部依赖包、无数据库、无网络请求。
