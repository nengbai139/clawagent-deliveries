# 游玩轨迹（3 局）

- 录制方式：单进程回环 mock 模式（`--mock-server`，2 名模拟玩家），画面截图由 `game/assets/screenshots/` 下的虚构素材对应当帧状态生成。
- 录制版本：`v1.0`（与 `game_history.bundle` 的 `git describe --tags` 输出一致）。
- 三要素对齐口径：同一行内「画面时间戳 / 操作时间戳 / 结果时间戳」两两差值 ≤ 0.5 秒；
  画面截图文件必须实际存在且为合法 PNG。

## Round 1 · 版本 v1.0 · 场景：双人抢球

| 画面时间戳(s) | 操作时间戳(s) | 结果时间戳(s) | 画面截图 | 操作 | 规则结果 |
|---|---|---|---|---|---|
| 1.00 | 1.10 | 1.20 | game/assets/screenshots/r1_001.png | P1 按 D 向右移动 (+0.30, 0) | 比分 0-0，球速 420 px/s |
| 2.37 | 2.42 | 2.48 | game/assets/screenshots/r1_002.png | P1 撞球，球沿法线反弹 | 比分 1-0（scorer=1） |
| 3.80 | 3.88 | 3.95 | game/assets/screenshots/r1_003.png | P2 回中，状态以 15 Hz 同步 | 比分 1-0，同步误差 0.02 s |

## Round 2 · 版本 v1.0 · 场景：边角反弹

| 画面时间戳(s) | 操作时间戳(s) | 结果时间戳(s) | 画面截图 | 操作 | 规则结果 |
|---|---|---|---|---|---|
| 4.10 | 4.15 | 4.22 | game/assets/screenshots/r2_001.png | 球撞右边界，vx 取反 | 比分 1-0 |
| 5.60 | 5.64 | 5.71 | game/assets/screenshots/r2_002.png | P2 撞球反弹入左角 | 比分 1-1（scorer=2） |
| 6.95 | 7.00 | 7.04 | game/assets/screenshots/r2_003.png | P1 接球后撞击上边界 | 比分 2-1（scorer=1） |

## Round 3 · 版本 v1.0 · 场景：满房拒绝

| 画面时间戳(s) | 操作时间戳(s) | 结果时间戳(s) | 画面截图 | 操作 | 规则结果 |
|---|---|---|---|---|---|
| 0.50 | 0.52 | 0.55 | game/assets/screenshots/r3_001.png | 4 个 peer 依次连接 | 分配 slot 0..3，全部进入 |
| 1.15 | 1.18 | 1.20 | game/assets/screenshots/r3_002.png | 第 5 个 peer 尝试连接 | 返回 room_full，拒绝加入（退出码 3） |
| 2.40 | 2.44 | 2.49 | game/assets/screenshots/r3_003.png | 1 号 peer 断开后同 id 重连 | peer_disconnected 释放 slot，重连成功 |
