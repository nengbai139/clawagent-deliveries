# 交付结构与格式说明（STRUCTURE）

## 1. 目录树

```text
b3_mp_trajectory_07700/
├── README.md
├── STRUCTURE.md
├── SOURCES.md
├── LICENSE.md
├── requirements.txt
├── project/
│   ├── README.md
│   ├── simulator.py                     # 多进程模拟器 CLI（评审可直接运行）
│   ├── UnityProject/Assets/Scripts/
│   │   ├── GameManager.cs               # 大厅→房间→对局 状态机
│   │   ├── PlayerController.cs          # 输入采集 + 帧写入（同一毫秒时间戳）
│   │   └── ResultLogger.cs              # result_log 落盘 + 字段校验
│   └── sim/
│       ├── config.py                    # 配置载体（seed.json + 环境变量）
│       ├── engine.py                    # 多进程 Player 实例模拟与落盘
│       └── run.py                       # 命令行入口
├── trajectory/
│   ├── frame_log.csv                    # 帧号、时间戳(ms)、场景 ID、玩家 ID、ClientId、坐标、动画状态（画面层）
│   ├── input_log.csv                    # 时间戳(ms)、场景 ID、玩家 ID、键位、事件类型
│   ├── result_log.json                  # 对局 ID、胜负、分数、时长、版本号
│   └── align_check.py                   # 对齐/版本校验脚本（ALIGN_OK / ALIGN_FAIL / VERSION_MISSING）
├── review/
│   ├── playtest_report.md               # 试玩评审（场景、版本、评价、问题）
│   └── bug_repro.md                     # Bug 复现（Bug ID、步骤、关联场景、关联版本）
└── meta/
    ├── version_history.md               # 版本历史（v0.9.0 / v1.0.0）
    ├── scene_map.md                     # 三幕场景表与帧范围
    └── seed.json                        # 生成参数与默认值
```

## 2. 轨迹三要素格式

### 2.1 `trajectory/frame_log.csv`

CSV，UTF-8，逗号分隔，首行为表头，共 18000 条数据行。

| 列名 | 类型 | 说明 |
| --- | --- | --- |
| `match_id` | string | 对局 ID，格式 `M-0001` ~ `M-0010` |
| `frame_no` | int | 每局内从 0 连续编号（0~449），跨幕不重置 |
| `timestamp_ms` | int | 对局内相对毫秒时间戳，`frame_no × 20` |
| `scene_id` | string | 场景 ID：`lobby` / `room` / `match` |
| `player_id` | string | 玩家 ID：`player-1` ~ `player-4` |
| `client_id` | int | 虚拟 ClientId，每局每玩家唯一 |
| `pos_x` | float（2 位小数） | 画面层：玩家在该帧的世界坐标 X（0~100，确定性随机游走） |
| `pos_y` | float（2 位小数） | 画面层：玩家在该帧的世界坐标 Y（0~100，确定性随机游走） |
| `anim_state` | string | 画面层：该帧动画/移动状态 `run` / `idle` |

### 2.2 `trajectory/input_log.csv`

CSV，UTF-8，逗号分隔，首行为表头，共 360 条数据行。

| 列名 | 类型 | 说明 |
| --- | --- | --- |
| `match_id` | string | 对局 ID |
| `timestamp_ms` | int | 输入事件毫秒时间戳（相对对局起点） |
| `scene_id` | string | 输入所在场景 ID |
| `player_id` | string | 产生输入的玩家 ID |
| `client_id` | int | 虚拟 ClientId（与 frame_log 同玩家同值） |
| `key` | string | 键位：`W`/`A`/`S`/`D`/`SPACE`/`E` |
| `event_type` | string | `key_down` / `key_up` |

### 2.3 `trajectory/result_log.json`

JSON 对象，`schema = b3.result_log.v1`，`results` 数组长度 10。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `results[].match_id` | string | 对局 ID |
| `results[].match_no` | int | 对局序号 1~10 |
| `results[].scene_ids` | string[] | 固定 `["lobby","room","match"]` |
| `results[].players[]` | object[] | `player_id` / `client_id` / `score` |
| `results[].winner` | string | 获胜玩家 ID（最高分，同分取 player_index 最小） |
| `results[].winner_client_id` | int | 获胜玩家虚拟 ClientId |
| `results[].score` | int | 获胜玩家分数 |
| `results[].duration_ms` | int | 对局时长（毫秒），`450 × 20 = 9000` |
| `results[].version` | string | 版本号，关联 `meta/version_history.md` |
| `results[].result_status` | string | 固定 `completed` |

说明：模拟器（`project/simulator.py`）把 10 局结果聚合写入 `trajectory/result_log.json`；
Unity 版 `ResultLogger.cs` 按局写入 `trajectory/result_<matchId>.json`（字段与本表一致，`winner_client_id` 为字符串形式），
两种载体字段口径一致。

结果字段名一览：`match_id`、`match_no`、`scene_ids`、`players`、`winner`、`winner_client_id`、`score`、`duration_ms`、`version`、`result_status`。

## 3. 对齐规则

0. **三要素对应**：画面层 = `frame_log.csv` 逐帧状态（`pos_x`/`pos_y`/`anim_state` + 场景/玩家/时间戳）；操作层 = `input_log.csv` 输入事件；结果层 = `result_log.json` 对局结果。三层共用 `match_id`、`scene_id`、`timestamp_ms` 对齐。
1. **时间戳口径**：`frame_log.csv` 与 `input_log.csv` 共用对局内相对毫秒时间戳；
   同一帧所有玩家共享同一 `frame_no` 与 `timestamp_ms`。
2. **归并键**：输入事件按 `(match_id, scene_id, player_id)` 分组，与同组帧时间戳归并。
3. **最近帧误差**：每条输入事件取同组最近帧，误差 = `|input.timestamp_ms - nearest_frame.timestamp_ms|`；
   阈值 `align_tolerance_ms = 5 ms`（来自 `meta/seed.json`，可环境变量/参数覆盖）。
4. **判定**：所有事件误差 ≤5 ms 输出 `ALIGN_OK` 且退出码 0；超阈值输出 `ALIGN_FAIL` 退出码 1；
   `result_log.json` 的 `version` 不在 `meta/version_history.md` 时输出 `VERSION_MISSING` 退出码 1。
5. **实测结果**：当前提交数据 `max_error_ms = 4`、`inputs = 360`、`frames = 18000`、`matches = 10`，`ALIGN_OK`。

## 4. 按类别取用方式

| 类别 | 路径 | 取用方式 |
| --- | --- | --- |
| 可运行工程 | `project/` | Unity 打开 `UnityProject` 运行 Play Mode；或 `python3 project/simulator.py` 本地多进程运行 |
| 游玩轨迹 | `trajectory/` | 读取三份日志；`python3 trajectory/align_check.py` 复核对齐与版本 |
| 试玩评审 | `review/` | 按 `版本号 + 场景 ID + 对局 ID` 查 `playtest_report.md` / `bug_repro.md` |
| 元数据/版本 | `meta/` | `version_history.md` 查版本，`scene_map.md` 查场景帧范围，`seed.json` 查生成参数 |

## 5. 可供量

| 指标 | 数值 | 统计口径 |
| --- | --- | --- |
| 对局 | 10 局 | `result_log.json` `results` 条目数 |
| 场景 | 3 幕 | `lobby` / `room` / `match` |
| 帧记录 | 18000 行 | `frame_log.csv` 数据行（不含表头；10×3×150×4） |
| 输入事件 | 360 条 | `input_log.csv` 数据行（不含表头；10×3×3×4） |
| 评审问题 | 6 条 | `playtest_report.md` 3 条 + `bug_repro.md` 3 条 |

## 6. 合规范围

- 全部文件由自写代码或固定种子 `7700` 生成的虚构数据构成；
- 不含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容；
- 允许用于 AI 模型训练、评测与改写加工，详见 `LICENSE.md` 与 `SOURCES.md`。
