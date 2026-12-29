# 可运行工程（project/）

本目录包含两类等价工程载体：

1. **Unity 2021.3 LTS 工程源码**：`UnityProject/Assets/Scripts/`
   - `GameManager.cs`：大厅（lobby）→ 房间（room）→ 对局（match）三幕状态机，对局结束调用 `ResultLogger.WriteResult()`；
   - `PlayerController.cs`：`Update()` 每帧追加 `frame_log.csv`，`OnInputEvent()` 追加 `input_log.csv`，共用毫秒时间戳；
   - `ResultLogger.cs`：按局写入 `trajectory/result_<matchId>.json`（含 `match_id` / `winner` / `score` / `duration_ms` / `version` 等字段，缺失即抛异常）；版本号读自 `meta/version_history.md`。模拟器则把 10 局聚合为 `trajectory/result_log.json`，字段口径一致。
   - 依赖：Unity 2021.3 LTS + Netcode for GameObjects 1.2.0。将 `UnityProject/` 作为 Unity 工程 Assets/Scripts 放入并在 Play Mode 运行；
     4 个 NetworkObject 玩家实例对应虚拟 ClientId（`1000 + matchNo×10 + playerIndex`），日志写入 `../trajectory/`。
2. **本地多进程模拟器（无 Unity 兜底，方案 §3）**：`simulator.py` + `sim/`
   - 每个 Player 实例在独立子进程中运行（`multiprocessing`，默认 4 个 worker），记录虚拟 ClientId；
   - 与 Unity 版共用同一日志格式、同一三幕顺序、同一毫秒时间戳口径；画面层逐帧写出 `pos_x`/`pos_y`/`anim_state`（确定性随机游走）；
   - 评审端无需 Unity / Netcode / 网络，单人可运行。

## 运行

```bash
# 在 b3_mp_trajectory_07700/ 目录下
python3 project/simulator.py
python3 trajectory/align_check.py

# 覆盖参数示例（无需改代码）
B3_MATCHES=2 python3 project/simulator.py --output-dir /tmp/b3_out
python3 trajectory/align_check.py --trajectory-dir /tmp/b3_out
```

参数说明见交付包根 `README.md` 的「参数/配置载体」表与 `meta/seed.json`。
