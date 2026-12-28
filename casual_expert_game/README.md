# 星屑点击场（休闲小品·专家）· 可运行工程

`version=1.0.0` / `scene_id=scene_01` / 10 FPS / 600 帧 / 60 秒 / 目标分 700 / 初始 5 条命。

## 结构

- Unity 2022.3 LTS 工程脚本（`Assets/Scripts/GameManager.cs`、`Assets/Scripts/ScoreCounter.cs`、`ProjectSettings/ProjectVersion.txt`）。
- 无 Unity 环境也可运行的确定性 headless 引擎（`engine/game.py`、`engine/autoplay.py`、`engine/render.py`、`run_game.py`）。规则与 C# 脚本同构，轨迹由该引擎确定性生成。

## 快速开始（在仓库根目录执行）

```bash
python3 -m pip install Pillow==13.0.0     # 仅重新渲染 600 帧 PNG 时需要；headless 运行/校验只需标准库
python3 casual_expert_game/run_game.py --headless --seed 20261228
python3 scripts/verify_alignment.py --session session_01
python3 scripts/check_structure.py
python3 -m pytest tests/game --confcutdir=tests/game -q
```

重新录制会话（会覆盖 `trajectory/session_01`，结果确定）：

```bash
python3 scripts/record_trajectory.py --session session_01 --seed 20261228
```

## 说明

- 构建环境没有 Unity Editor，因此本单实际可执行入口是 headless 引擎；Unity 脚本按同一规则与字段实现，供需要 Unity Editor 时导入核对。
- 详细结构、字段、对齐规则、来源授权见仓库根 `STRUCTURE.md`、`SOURCES.md`、`LICENSE.md` 与 `docs/orders/16694.md`。
