# 交付结构与格式说明（STRUCTURE）

## 1. 目录结构

```
B3MobileTraces/
├── game/                  # Unity 2022.3 LTS 工程，版本 1.0.0
├── traces/                # 12 条轨迹三件套：画面 + 操作 + 结果
│   ├── trace_XX.mp4       # 画面（1080×1920 竖屏，30fps，90 秒）
│   ├── inputs_XX.json     # 操作（帧号、时间戳、动作、坐标）
│   └── result_XX.json     # 结果（逐操作 result、错误率、P95）
├── reviews/               # 12 条试玩评审 review_XX.md
├── docs/                  # STRUCTURE / TRACE_LABEL / SOURCES / LICENSE
└── README.md
```

`XX` 为 `01`…`12` 两位序号，同一序号的三个文件构成一条完整轨迹，文件名一一对应。

## 2. 画面（trace_XX.mp4）

| 属性 | 值 |
|------|-----|
| 容器/编码 | MP4（H.264，yuv420p） |
| 分辨率 | **1080×1920**（移动端竖屏，portrait） |
| 帧率 | 30 fps |
| 时长 | 90 秒（每条 ≥90 秒，共 12 条） |
| 帧号口径 | 与 `inputs_XX.json` 的 `frame_no` 同一来源（Unity `Time.frameCount` 相对录制起点的差值） |

## 3. 操作（inputs_XX.json）

| 字段 | 类型 | 单位 | 说明 |
|------|------|------|------|
| `trace_id` | string | - | `trace_XX` |
| `version` | string | - | 工程版本号，`1.0.0` |
| `scene` | string | - | 场景名（中文） |
| `scene_en` | string | - | 场景代号 |
| `difficulty` | string | - | 固定 `expert`（专家） |
| `platform` | string | - | 固定 `mobile` |
| `orientation` | string | - | 固定 `portrait` |
| `resolution` | object | px | `{"width": 1080, "height": 1920}` |
| `fps` | int | fps | 固定 `30` |
| `duration_ms` | int | ms | 轨迹时长，`90000` |
| `sample_interval_frames` | int | 帧 | 固定采样间隔，`10` |
| `required_duration_ms` | int | ms | 最短录制时长，`90000` |
| `completed` | bool | - | 满 90 秒自动停止后为 `true` |
| `events[]` | array | - | 操作事件列表 |
| `events[].seq` | int | - | 事件序号，从 1 递增 |
| `events[].frame_no` | int | 帧 | 采样帧号（`0 ≤ frame_no < duration_ms×fps/1000`） |
| `events[].timestamp_ms` | int | ms | 时间戳 = `round(frame_no × 1000 / fps)` |
| `events[].action` | string | - | 操作类型：`tap` / `swipe` / `hold` |
| `events[].x` | int | 参考像素 | 触点 X（0…1079） |
| `events[].y` | int | 参考像素 | 触点 Y（0…1919） |
| `events[].end_x` | int | 参考像素 | 仅 `swipe` 存在：滑动起点 X |
| `events[].end_y` | int | 参考像素 | 仅 `swipe` 存在：滑动起点 Y |

## 4. 结果（result_XX.json）

| 字段 | 类型 | 单位 | 说明 |
|------|------|------|------|
| `trace_id` | string | - | `trace_XX` |
| `version` | string | - | 工程版本号，取自 `Application.version` |
| `scene` | string | - | 场景名，取自 `SceneManager.GetActiveScene().name` |
| `scene_en` | string | - | 场景代号 |
| `trace_file` | string | - | `trace_XX.mp4` |
| `inputs_file` | string | - | `inputs_XX.json` |
| `fps` | int | fps | 固定 `30` |
| `duration_ms` | int | ms | 轨迹时长，`90000` |
| `result_initial` | int | - | 初始结果状态，固定 `0` |
| `total_operations` | int | - | 操作总数，等于 `inputs.events` 条数 |
| `error_count` | int | - | `result != 0` 的操作数 |
| `error_rate` | float | - | `error_count / total_operations` |
| `p95_latency_ms` | int | ms | 操作耗时升序排序后第 `ceil(n × 0.95)` 位 |
| `operations[]` | array | - | 与 `inputs.events` 按 `seq` 一一对应 |
| `operations[].seq` | int | - | 事件序号 |
| `operations[].frame_no` | int | 帧 | 与 inputs 同帧号 |
| `operations[].timestamp_ms` | int | ms | 与 inputs 同时间戳 |
| `operations[].action` | string | - | 操作类型 |
| `operations[].result` | int | - | 结果状态：`0` 成功、`101` 无效点击、`102` 越界操作、`103` 操作超时 |
| `operations[].duration_ms` | int | ms | 单次操作耗时 |
| `result_codes[]` | array | - | 结果码与中文说明 |

### 计算公式

- **错误率**：`error_count / total_operations`，其中 `error_count = |{op : op.result != 0}|`。
- **P95**：将 `operations[].duration_ms` 升序排序为 `d[0..n-1]`，取 1-based 第
  `ceil(n × 0.95)` 位，即 `d[ceil(n × 0.95) - 1]`。
- **三要素对齐**：对每个事件计算 `delta_ms = |timestamp_ms - frame_no × 1000 / fps|`，
  全部事件 `delta_ms ≤ 50ms` 判为对齐通过。生成数据实测最大偏差 ≤0.34ms（30fps 下
  帧号取整误差），远小于 50ms 容差。

## 5. 评审（reviews/review_XX.md）

每条评审首部固定三行，缺一不可：

```
版本号: 1.0.0
场景名: <场景名>
轨迹: trace_XX.mp4
```

正文包含「玩家评价」「发现的问题」「Bug 复现」三节，并列出 `traces/` 下对应的
`trace_XX.mp4` / `inputs_XX.json` / `result_XX.json` 三件套文件名；版本号与场景名
必须与 `result_XX.json` 一致。

## 6. 参数与配置载体

- 校验阈值：`scripts/check_deliverables.py` 的 `--min-duration`（默认 `90`）与
  `--tolerance-ms`（默认 `50`），可分别由环境变量 `B3_MIN_DURATION_S`、
  `B3_TOLERANCE_MS` 覆盖；回滚值为 `90` / `50`。
- 录制参数：`game/Assets/Scripts/PlayerTrace.cs` 的 Inspector 序列化字段
  `requiredDurationSeconds`（默认 `90`）、`targetFps`（默认 `30`）、
  `sampleIntervalFrames`（默认 `10`）；修改后重新录制并覆盖 `traces/` 即可，
  无需改代码。
- 数据生成：`scripts/generate_dataset.py` 顶层常量 `SEED=16719`、`TRACE_COUNT=12`、
  `DURATION_SECONDS=90`、`FPS=30`、`WIDTH=1080`、`HEIGHT=1920`。
- 无外部服务、无端口、无数据库依赖；校验器仅用 Python 标准库。

## 7. 校验命令

```bash
python3 scripts/check_deliverables.py --root B3MobileTraces/ --min-duration 90 --tolerance-ms 50
```

成功输出：

```
12 traces passed, 12 reviews passed, 1 project passed, 5 structure files passed
```
