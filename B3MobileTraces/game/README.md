# B3MobileTraces · Unity 工程（v1.0.0）

虚构自研的移动端竖屏小游戏工程，仅用于生成「游玩轨迹」评测素材。
不含任何真实生产数据、有效凭证、个人隐私或第三方商用素材。

## 环境

- Unity 2022.3 LTS（`ProjectSettings/ProjectVersion.txt`: `2022.3.21f1`）
- C# 8.0 兼容写法，仅依赖 Unity 内置模块（`Packages/manifest.json`）
- 无外部付费 SDK、无外部素材包

## 运行步骤

1. 用 Unity 2022.3 LTS 打开 `game/` 目录（首次导入会生成 `Library/`，已被 `.gitignore` 排除）。
2. 打开 `Assets/Scenes/SampleScene.unity`，场景内 `GameRoot` 已挂载
   `GameController.cs` 与 `PlayerTrace.cs`；`traceIndex` / `sceneEn` 在 Inspector 中按订单配置。
3. 切换到 Game 视图，分辨率设为 **1080×1920 竖屏**（PlayerSettings 默认已是 Portrait 1080×1920），
   点击 Play。
4. `PlayerTrace` 每 10 帧采样一次触控，写入
   `Application.persistentDataPath/traces/inputs_XX.json`；满 90 秒自动停止，
   触发 `GameController` 写入同目录 `result_XX.json`。
5. 录制画面（1080×1920、30fps、90 秒）保存为 `trace_XX.mp4`，与上述两个 JSON 组成三件套。

## 无 Unity 环境的兜底

`B3MobileTraces/traces/` 内的 `trace_XX.mp4` + `inputs_XX.json` + `result_XX.json`
为自包含交付物，可直接离线播放与校验，无需打开 Unity：

```bash
python3 B3MobileTraces/scripts/check_deliverables.py --root B3MobileTraces/ --min-duration 90 --tolerance-ms 50
```

## 关键脚本

| 文件 | 职责 |
|------|------|
| `Assets/Scripts/PlayerTrace.cs` | 固定帧间隔采样触控坐标，写入 `inputs_XX.json`；满 `requiredDurationSeconds`（默认 90）自动停止 |
| `Assets/Scripts/GameController.cs` | 读取 `Application.version` 与 `SceneManager.GetActiveScene().name`，记录操作结果，计算错误率与 P95，写入 `result_XX.json` |
