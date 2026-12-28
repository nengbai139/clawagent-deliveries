# STRUCTURE · 交付结构与格式说明（订单 16694）

交付主题：**休闲小品·专家级** 游戏游玩轨迹评测素材（可运行工程 + 轨迹三要素 + 试玩评审 + 来源授权）。
统一版本号：`version=1.0.0`；场景号：`scene_id=scene_01`；每局 `600` 帧 / `60` 秒（10 FPS，每帧 100 ms）。

## 目录树

```text
casual_expert_game/                 # 可运行工程（Unity 2022.3 LTS 脚本 + headless 参考引擎）
├── Assets/Scripts/GameManager.cs   # 开局/生成/输入/结算；锁定 version=1.0.0、scene_id=scene_01
├── Assets/Scripts/ScoreCounter.cs  # score/combo/lives 与 run_result 字段输出
├── ProjectSettings/ProjectVersion.txt  # m_EditorVersion: 2022.3.62f1
├── engine/                         # 纯标准库确定性引擎（无 Unity 也可运行/复算）
│   ├── game.py                     # 规则、LCG 随机数、run_replay
│   ├── autoplay.py                 # 确定性自动玩家，产出 move/tap 输入
│   └── render.py                   # 1280×720 PNG 渲染（Pillow）
├── run_game.py                     # headless 运行入口
└── scripts/                        # 兼容入口（等价于仓库根 scripts/）
trajectory/
└── session_01/                     # 轨迹录制（一套=一局）
    ├── frame_0000.png … frame_0599.png   # 600 张 1280×720 画面帧
    ├── input_log.jsonl             # 操作日志（每帧 1 条 move，tap 为同帧事件）
    └── run_result.json             # 结算结果
reviews/
└── review_01.md                    # 试玩评审（关联 version/scene_id/evidence_frames）
STRUCTURE.md                        # 本文件
SOURCES.md                          # 逐类交付物来源与授权表
LICENSE.md                          # 授权条款（允许训练、允许改写加工）
scripts/
├── record_trajectory.py            # 确定性录制脚本
├── verify_alignment.py             # 三要素对齐校验（纯标准库）
└── check_structure.py              # 五项交付物/可供量/来源授权核对
```

## 对齐规则

1. 一帧的固定顺序（录制与重放同构）：`begin_frame`（按帧计划生成目标）→ 应用该帧 `tap` → `end_frame`（过期目标扣命、帧号 +1）。
2. `input_log.jsonl` 的 `frame` 为主键：帧号 `0..599` **每帧恰好 1 条 `move`** 事件，且 `x,y` 落在 `1280×720` 画布内；`tap` 事件与 `move` 同帧可选多次（本会话 54 次）。
3. `frame_%04d.png` 与帧号一一对应：必须恰好 `frame_0000.png` 至 `frame_0599.png` 共 600 张，每张解码尺寸 `1280×720`；缺帧、多余帧、文件名不合规均判失败。
4. `run_result.json` 的 `session_id` 必须等于轨迹目录名（`session_01`），`time_ms == total_frames * 100 == 60000`。
5. 结算可复算：用 `run_result.json` 的 `seed` 与 `input_log.jsonl` 的 `tap` 事件重放整局，得到的 `score/lives_left/result/...` 必须与 `run_result.json` 完全一致。
6. 对齐率 = 同时满足「PNG 存在且 1280×720」+「该帧有 move 事件」的帧数 ÷ 600；合格线为 `100%`，且 `ok=true` 还要求结果字段/重放一致。

## 字段表

### `input_log.jsonl`（每行一个 JSON 对象）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `frame` | int | 帧号，`0..599`（10 FPS，第 f 帧对应 `t = f * 100 ms`） |
| `event` | string | `move`（每帧恰好 1 条，记录光标位置）或 `tap`（点击事件） |
| `x` | int | 画布横坐标（像素，`0..1279`） |
| `y` | int | 画布纵坐标（像素，`0..719`） |

### `run_result.json`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `session_id` | string | 会话 ID，与目录名一致：`session_01` |
| `score` | int | 结算分数（目标分 700；普通目标 10×combo 上限 10 倍，金色目标 50，炸弹 -40） |
| `time_ms` | int | 本局时长毫秒，`60000` |
| `version` | string | 工程版本，`1.0.0` |
| `scene_id` | string | 场景 ID，`scene_01` |
| `result` | string | `cleared` / `timeout` / `game_over` |
| `total_frames` | int | 总帧数，`600` |
| `frame_rate_hz` | int | 录制帧率，`10` |
| `seed` | int | 确定性随机种子，`20261228` |
| `taps_count` | int | `tap` 事件数，`54` |
| `lives_left` | int | 剩余生命，`3`（初始 5） |
| `targets_spawned` / `targets_hit` / `targets_missed` / `bombs_hit` | int | 生成 67 / 命中 54 / 漏点 2 / 误触炸弹 0 |
| `target_score` | int | 通关目标分，`700` |

### `reviews/review_01.md`

| 字段 | 说明 |
| --- | --- |
| `review_id` | 评审编号 `review_01` |
| `version` | 对应工程版本 `1.0.0` |
| `scene_id` | 对应场景 `scene_01` |
| `player_name` | 虚构玩家化名（标注「虚构」），不含真实个人信息 |
| `issue` | 问题摘要 |
| `severity` | `low` / `medium` / `high` |
| `steps_reproduce` | 可复现步骤（关联帧号） |
| `evidence_frames` | 证据帧号数组，必须全部存在于本轨迹（`0..599`） |

## 版本与场景对照表

| version | scene_id | 场景名称 | 帧率 | 帧数 | 会话目录 | 评审 |
| --- | --- | --- | --- | --- | --- | --- |
| `1.0.0` | `scene_01` | 星屑点击场（休闲小品·专家） | 10 FPS | 600 | `trajectory/session_01/` | `reviews/review_01.md` |

## 可供量

- 可供量：1 套（1 条完整一局，session_id=session_01，600 帧 / 60 秒，1280×720）
- 统计口径：一套 = 一局完整会话（开局「开始」→ 过程 → 结算 `run_result.json`），含全部 600 帧画面、600 帧操作日志锚点与 1 份结算。
- 已交付数量与声明一致：`trajectory/` 下会话目录数 = 1。
- 类比扩展（本单未交付，仅说明可复现方式）：更换 `seed` 可确定性生成同类新会话，不改变主题与规则。
