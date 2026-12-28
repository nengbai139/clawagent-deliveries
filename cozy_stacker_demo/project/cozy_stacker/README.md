# cozy_stacker · 可运行工程（Unity 2022.3 LTS）

- 引擎：Unity 2022.3 LTS（见 `ProjectSettings/ProjectVersion.txt`：`m_EditorVersion: 2022.3.42f1`）。
- 关卡：`Level_01`（StackRoom）、`Level_02`（TowerYard）、`Level_03`（MoonShelf），见 `Assets/Scripts/LevelDefinition.cs`。
- 版本：`0.1.2`（`LevelDefinition.Version`）。
- 核心脚本：
  - `Assets/Scripts/GameManager.cs`：三关加载、版本标识、场景切换；`level_id` 非法回退 `Level_01`。
  - `Assets/Scripts/TrajectoryRecorder.cs`：固定 30fps 采样写 CSV（`frame_ms,level_id,scene,action,result`），超过 900 帧停止并标记 `pending`。
  - `Assets/Scripts/LevelDefinition.cs`：关卡/场景/可供量常量。
  - `Assets/Editor/CozyStackerSceneBuilder.cs`：菜单 `CozyStacker/Build Level Scenes` 生成三关场景并写入 Build Settings。

## 在 Unity 中运行

1. 用 Unity Hub 以 Unity 2022.3 LTS 打开本目录（`project/cozy_stacker/`）。
2. 点菜单 **CozyStacker → Build Level Scenes**，生成 `Assets/Scenes/Level_01.unity` ~ `Level_03.unity`。
3. 打开任一场景点 Play，或在 Build Settings 里构建后运行。

## 没有 Unity 许可证时的离线复核

本目录 `Sim/headless_game.py` 是纯 Python 标准库的无头参考运行时，与上述 C# 规则一致，
可确定性重放三关并重新生成轨迹 CSV、截图与 `engine.log`（在 `cozy_stacker_demo/` 目录下执行）：

```bash
python3 project/cozy_stacker/Sim/headless_game.py --out-dir /tmp/cozy_stacker_out
python3 trajectory/verify.py \
  --csv /tmp/cozy_stacker_out/cozy_stacker_trajectory.csv \
  --frames /tmp/cozy_stacker_out/frames/ \
  --engine-log /tmp/cozy_stacker_out/engine.log
```
