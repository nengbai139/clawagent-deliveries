# cozy_stacker 交付结构 / 格式说明（STRUCTURE）

- 交付主题：休闲小品·游玩轨迹（规模难度：困难）
- 工程版本：`0.1.2`（`project/cozy_stacker/Assets/Scripts/LevelDefinition.cs::LevelDefinition.Version`）
- 数据性质：全部为虚构测试数据，由脚本生成，不含真实生产数据、有效凭证或个人隐私
- 帧率口径：固定 30fps；`frame_ms` 自首局开始累计毫秒

## 1. 三类材料与目录结构

| 类别 | 路径 | 说明 |
|---|---|---|
| 可运行工程 | `project/cozy_stacker/` | Unity 2022.3 LTS 工程：`Level_01`~`Level_03` 三关、`GameManager.cs`、`TrajectoryRecorder.cs`、`LevelDefinition.cs`，以及离线参考运行时 `Sim/headless_game.py` |
| 游玩轨迹 | `trajectory/` | `cozy_stacker_trajectory.csv`（900 帧对帧表）、`frames/`（900 张 480×270 截图）、`engine.log`（逐帧引擎采样时间）、`verify.py`（对齐校验脚本） |
| 试玩评审 | `review/playtest_scorecard.md` | 3 个场景评分 + 1 条 Bug 复现卡（带版本与 level_id/scene） |

```text
cozy_stacker_demo/
├── STRUCTURE.md
├── SOURCES.md
├── LICENSE
├── project/cozy_stacker/
│   ├── ProjectSettings/ProjectVersion.txt
│   ├── Packages/manifest.json
│   ├── README.md
│   ├── Assets/Scripts/{LevelDefinition,GameManager,TrajectoryRecorder}.cs
│   ├── Assets/Editor/CozyStackerSceneBuilder.cs
│   └── Sim/headless_game.py
├── trajectory/
│   ├── cozy_stacker_trajectory.csv
│   ├── engine.log
│   ├── verify.py
│   └── frames/L<level>_F<row>.png
└── review/playtest_scorecard.md
```

## 2. 轨迹 CSV 格式

文件：`trajectory/cozy_stacker_trajectory.csv`，UTF-8，无引号，逗号分隔，首行为表头：

```text
frame_ms,level_id,scene,action,result
```

| 列名 | 类型 | 取值口径 |
|---|---|---|
| `frame_ms` | int | 自首局开始累计毫秒；30fps，逐帧四舍五入 `(row_index_0_based * 1000 + 15) // 30`，增量 33/34ms |
| `level_id` | string | 仅 `Level_01` / `Level_02` / `Level_03` |
| `scene` | string | 与 `level_id` 一一对应：`Level_01_StackRoom` / `Level_02_TowerYard` / `Level_03_MoonShelf` |
| `action` | enum | 仅 `move_left` / `move_right` / `drop` / `wait` |
| `result` | enum | 仅 `success` / `fail` / `pending`（非 drop 帧为 `pending`） |

- 行数：900 条数据行（不含表头）；Row 1~360 = `Level_01`，Row 361~630 = `Level_02`，Row 631~900 = `Level_03`。
- 操作节拍：每 30 帧一循环（0~9 `move_left`、10~19 `move_right`、20 `drop`、21~29 `wait`）。

## 3. 截图格式

- 目录：`trajectory/frames/`，共 900 张 PNG。
- 命名：`L<level:02d>_F<row:04d>.png`，与 CSV 行号一一对应（行号从 1 起）。
  例：CSV 第 1 行 `Level_01` → `L01_F0001.png`；第 381 行 `Level_02` → `L02_F0381.png`。
- 尺寸：480×270，8-bit RGB PNG；由 `headless_game.py` 程序化绘制，无外部美术素材。

## 4. engine.log 与对齐口径

- 首行头：`# engine=cozy_stacker headless-reference version=0.1.2 fps=30 rows=900`
- 每条记录：`row=<n> frame_ms=<csv_ms> level_id=<...> scene=<...> engine_frame_ms=<采样值>`
- 对齐误差（帧）= `|engine_frame_ms - frame_ms| * 30 / 1000`；取 P95，阈值 ≤ 1 帧（本交付实测 `P95_error=0.99`）。

## 5. 可供量

- **首版可供量：1350 帧 = 90 帧/局 × 5 局/级 × 3 级（3 关各 5 局）。**
- **本订单交付首局：900 帧 = 90 帧/局 × 10 局 = `Level_01` 4 局（360 帧）+ `Level_02` 3 局（270 帧）+ `Level_03` 3 局（270 帧）**，与 `cozy_stacker_trajectory.csv` 的 900 条数据行一致（30fps 共 30 秒）。
- 余量：450 帧（`Level_01` 1 局 + `Level_02` 2 局 + `Level_03` 2 局）。

## 6. 版本与场景定位

| level_id | scene | 交付 CSV 行 | 局数 | 版本 |
|---|---|---|---|---|
| `Level_01` | `Level_01_StackRoom` | 1~360 | 4 | 0.1.2 |
| `Level_02` | `Level_02_TowerYard` | 361~630 | 3 | 0.1.2 |
| `Level_03` | `Level_03_MoonShelf` | 631~900 | 3 | 0.1.2 |

- 试玩评审（`review/playtest_scorecard.md`）按 `level_id` + `scene` + 版本号定位；Bug 复现卡指向 CSV 第 381 行（`L02_F0381.png`，`frame_ms=12667`）。

## 7. 校验与复现命令

在 `cozy_stacker_demo/` 目录下执行：

```bash
python3 trajectory/verify.py \
  --csv trajectory/cozy_stacker_trajectory.csv \
  --frames trajectory/frames/ \
  --engine-log trajectory/engine.log
```

重新生成全部轨迹（确定性，可逐字节复核）：

```bash
python3 project/cozy_stacker/Sim/headless_game.py --out-dir trajectory
```
