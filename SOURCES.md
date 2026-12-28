# SOURCES · 来源、许可证与授权说明（订单 16694）

总体声明：本单全部源码、画面、轨迹、评审与文档均在本次任务内**自建**（由 `casual_expert_game/` 与 `scripts/record_trajectory.py` 确定性生成，种子 `seed=20261228`），不含任何第三方素材、联网服务、真实生产数据、有效凭证、个人隐私或无权对外交付的内容；评审玩家名为虚构化名。全部交付物**允许训练**（AI 模型训练与评测）且**允许改写**（改写加工再分发）。

## 逐类交付物来源表

| 交付物路径 | 数量/范围 | 来源 | 许可证 | 允许训练 | 允许改写 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `casual_expert_game/`（`Assets/Scripts/GameManager.cs`、`Assets/Scripts/ScoreCounter.cs`、`ProjectSettings/ProjectVersion.txt`） | Unity 工程脚本 3 个文件 | 本单自建（C# 手写，规则与 Python 引擎同构） | MIT（见 `LICENSE.md`） | 是 | 是 | 无第三方插件/资产商店内容；Unity 版本锁定 2022.3.62f1 |
| `casual_expert_game/engine/`（`game.py`、`autoplay.py`、`render.py`、`__init__.py`）与 `casual_expert_game/run_game.py` | 5 个文件 | 本单自建（Python 标准库 + Pillow 绘制） | MIT | 是 | 是 | 随机数用自带 LCG，无外部数据 |
| `trajectory/session_01/frame_0000.png` … `frame_0599.png` | 600 张，1280×720 PNG | 本单自建：`scripts/record_trajectory.py` 按 `seed=20261228`、`version=1.0.0`、`scene_id=scene_01` 渲染生成 | CC BY 4.0（见 `LICENSE.md`） | 是 | 是 | 全部为程序绘制的几何图形与文字，无真人影像/字体文件再分发（使用系统字体渲染） |
| `trajectory/session_01/input_log.jsonl` | 654 行（600 move + 54 tap） | 本单自建：确定性自动玩家 `engine/autoplay.py` 生成 | CC BY 4.0 | 是 | 是 | 与 600 帧按 `frame` 主键一一对齐 |
| `trajectory/session_01/run_result.json` | 1 份 | 本单自建：同局结算（`scripts/record_trajectory.py`） | CC BY 4.0 | 是 | 是 | 可由 `seed` + `input_log.jsonl` 重放复算 |
| `reviews/review_01.md` | 1 份 | 本单自建：试玩评审，玩家名「星野（虚构化名）」 | CC BY 4.0 | 是 | 是 | 不含真实个人信息；证据帧均为本轨迹内帧号 |
| `STRUCTURE.md` | 1 份 | 本单自建 | CC BY 4.0 | 是 | 是 | 目录树、对齐规则、字段表、版本场景表、可供量 |
| `SOURCES.md` | 1 份 | 本单自建 | CC BY 4.0 | 是 | 是 | 本来源表 |
| `LICENSE.md` | 1 份 | 本单自建 | CC BY 4.0 | 是 | 是 | 授权条款 |
| `scripts/record_trajectory.py` | 1 个脚本 | 本单自建 | MIT | 是 | 是 | 确定性录制，支持 `--seed` / `--session` |
| `scripts/verify_alignment.py` | 1 个脚本 | 本单自建 | MIT | 是 | 是 | 纯标准库三要素对齐校验 |
| `scripts/check_structure.py` | 1 个脚本 | 本单自建 | MIT | 是 | 是 | 五项交付物/可供量/授权核对 |
| `casual_expert_game/scripts/`（3 个兼容入口） | 3 个文件 | 本单自建 | MIT | 是 | 是 | 仅转发到仓库根 `scripts/` |
| `docs/orders/16694.md` | 1 份 | 本单自建 | CC BY 4.0 | 是 | 是 | 本单交付说明（不含 TASK.md 原文） |

## 合规核对

- 来源可追溯：所有文件均由仓库内脚本/源码生成，确定性种子 `20261228`；无外部下载素材。
- 授权覆盖 AI 模型训练与评测：是（`允许训练`）。
- 授权覆盖改写加工：是（`允许改写`）。
- 无真实生产数据、无有效凭证、无个人隐私：是（评审玩家名为虚构化名，画面纯程序绘制）。
- 第三方内容：无；未使用开源素材包/字体文件再分发，Pillow 仅为构建期绘图依赖（BSD-like，不随交付物再分发源码）。
