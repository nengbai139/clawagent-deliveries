# B3MobileTraces · 移动端专家级游玩轨迹数据集（v1.0.0）

本目录是一套**虚构自研**的移动端（竖屏 1080×1920）专家级游戏游玩轨迹交付材料，
包含可运行 Unity 工程、12 条轨迹录制（画面/操作/结果三要素）、12 条试玩评审，
以及结构、映射、来源与授权说明。所有代码与素材均为自写/自绘，按 MIT 授权，
允许用于 AI 模型训练、评测与改写加工。不含任何真实生产数据、有效凭证、
个人隐私或第三方商用素材。

## 交付结构

```
B3MobileTraces/
├── game/                          # 可运行 Unity 2022.3 LTS 工程（v1.0.0）
│   ├── Assets/Scripts/GameController.cs
│   ├── Assets/Scripts/PlayerTrace.cs
│   ├── Assets/Scenes/SampleScene.unity
│   ├── Assets/Materials/          # 自绘材质（3 个）
│   ├── Assets/Sprites/            # 自绘精灵（4 个 PNG）
│   ├── ProjectSettings/           # Unity 2022.3.21f1，Portrait 1080×1920
│   └── README.md                  # Unity 运行步骤
├── traces/                        # 12 条轨迹三件套（每条 3 个文件）
│   ├── trace_01.mp4 … trace_12.mp4        # 画面：1080×1920 竖屏，30fps，每条 90 秒
│   ├── inputs_01.json … inputs_12.json    # 操作：帧号/时间戳/动作/坐标
│   └── result_01.json … result_12.json    # 结果：逐操作 result、错误率、P95
├── reviews/                       # 12 条试玩评审 review_01.md … review_12.md
├── docs/
│   ├── STRUCTURE.md               # 结构与格式说明（字段、单位、对齐口径）
│   ├── TRACE_LABEL.md             # 版本-场景-轨迹映射表
│   ├── SOURCES.md                 # 逐文件来源与许可证
│   └── LICENSE.md                 # MIT + AI 训练/评测/改写授权
├── scripts/
│   ├── check_deliverables.py      # 自包含校验器（仅标准库）
│   └── generate_dataset.py        # 确定性数据生成器（SEED=16719）
└── README.md                      # 本文件
```

## 可供量（条数 + 每条时长 + 对应版本号）

- **12 条轨迹**（`traces/trace_01.mp4` … `trace_12.mp4`，每条时长 **90 秒**，
  均对应工程版本 **1.0.0**，移动端竖屏 1080×1920、30fps、难度：专家）
- **12 条评审**（`reviews/review_01.md` … `review_12.md`，每条关联版本 1.0.0、
  场景名与对应轨迹三件套）
- **1 个工程版本**（`game/`，Unity 2022.3 LTS，版本号 1.0.0）
- 合计：12 条轨迹 × 90 秒 = 1080 秒移动端专家级游玩轨迹素材，配套 12 条试玩评审。

| # | 轨迹 | 版本号 | 场景名 | 时长(s) | 难度 | 评审 |
|---|------|--------|--------|---------|------|------|
| 1 | `traces/trace_01.mp4` | 1.0.0 | 矿车回廊 | 90.0 | 专家 | `reviews/review_01.md` |
| 2 | `traces/trace_02.mp4` | 1.0.0 | 熔岩吊桥 | 90.0 | 专家 | `reviews/review_02.md` |
| 3 | `traces/trace_03.mp4` | 1.0.0 | 冰面回旋 | 90.0 | 专家 | `reviews/review_03.md` |
| 4 | `traces/trace_04.mp4` | 1.0.0 | 齿轮高塔 | 90.0 | 专家 | `reviews/review_04.md` |
| 5 | `traces/trace_05.mp4` | 1.0.0 | 暗涌水道 | 90.0 | 专家 | `reviews/review_05.md` |
| 6 | `traces/trace_06.mp4` | 1.0.0 | 风暴栈道 | 90.0 | 专家 | `reviews/review_06.md` |
| 7 | `traces/trace_07.mp4` | 1.0.0 | 镜像迷宫 | 90.0 | 专家 | `reviews/review_07.md` |
| 8 | `traces/trace_08.mp4` | 1.0.0 | 沙丘滑降 | 90.0 | 专家 | `reviews/review_08.md` |
| 9 | `traces/trace_09.mp4` | 1.0.0 | 磁暴广场 | 90.0 | 专家 | `reviews/review_09.md` |
| 10 | `traces/trace_10.mp4` | 1.0.0 | 藤蔓深井 | 90.0 | 专家 | `reviews/review_10.md` |
| 11 | `traces/trace_11.mp4` | 1.0.0 | 钟摆大厅 | 90.0 | 专家 | `reviews/review_11.md` |
| 12 | `traces/trace_12.mp4` | 1.0.0 | 星轨平台 | 90.0 | 专家 | `reviews/review_12.md` |

**同类可供量**：当前批次可交付上述 12 条（1080 秒）；同一生成器
（`scripts/generate_dataset.py`，固定种子）可按相同口径扩展场景与条数。

## 结构与格式说明

详见 [`docs/STRUCTURE.md`](docs/STRUCTURE.md)。核心口径：

- 画面：`traces/trace_XX.mp4`（H.264，1080×1920 竖屏，30fps，≥90 秒）。
- 操作：`traces/inputs_XX.json`，字段 `version`、`scene`、`fps`、`duration_ms`、
  `events[]`（`seq`、`frame_no`、`timestamp_ms`、`action`、`x`、`y`）。
- 结果：`traces/result_XX.json`，字段 `version`、`scene`、`total_operations`、
  `error_count`、`error_rate`、`p95_latency_ms`、`operations[]`（含 `result`）。
- 对齐判定：`|timestamp_ms - frame_no × 1000 / fps| ≤ 50ms`。
- 错误率 = `result != 0` 次数 / 操作总数；P95 = 升序排序后第 `ceil(n×0.95)` 位。
- 评审：`reviews/review_XX.md` 首部固定 `版本号:`、`场景名:`、`轨迹:` 三行。

## 快速开始（无需 Unity 即可复核）

要求：Python 3.10+（仅标准库，无第三方依赖）。

```bash
# 在仓库根目录执行
python3 scripts/check_deliverables.py --root B3MobileTraces/ --min-duration 90 --tolerance-ms 50

# 或在 B3MobileTraces/ 目录内执行
cd B3MobileTraces
python3 scripts/check_deliverables.py --root . --min-duration 90 --tolerance-ms 50
```

通过时输出：
`12 traces passed, 12 reviews passed, 1 project passed, 5 structure files passed`

## 参数与回滚

| 参数 | 载体 | 默认 | 说明 |
|------|------|------|------|
| 最短时长 | CLI `--min-duration` / 环境变量 `B3_MIN_DURATION_S` | `90` 秒 | 低于该值的轨迹判失败；回滚值 `90` |
| 对齐容差 | CLI `--tolerance-ms` / 环境变量 `B3_TOLERANCE_MS` | `50` ms | 帧号换算时间戳的最大偏差；回滚值 `50` |
| 采样间隔 | `game/Assets/Scripts/PlayerTrace.cs` 序列化字段 `sampleIntervalFrames` | `10` 帧 | Inspector 可改；改动后需重新录制 |
| 录制时长 | `game/Assets/Scripts/PlayerTrace.cs` 序列化字段 `requiredDurationSeconds` | `90` 秒 | Inspector 可改；改动后需重新录制 |
| 随机种子 | `scripts/generate_dataset.py` 常量 `SEED` | `16719` | 仅数据生成用；改动会改变数据 |

校验器不含硬编码路径/阈值：`--root` 无默认绝对路径（默认 `.`），阈值缺省读取上述环境变量或
CLI 参数；`tests/orders/test_16719_b3_mobile_traces.py` 用 AST 扫描确认校验脚本未写死
`B3MobileTraces` 绝对路径或绕过参数直接常量比较。

## 复现

```bash
# 重新生成 JSON/评审（确定性，与已提交文件逐字节一致）
python3 B3MobileTraces/scripts/generate_dataset.py --out-dir /tmp/b3-regen

# 连视频一起重新生成（需要 ffmpeg）
python3 B3MobileTraces/scripts/generate_dataset.py --out-dir /tmp/b3-regen --with-video --ffmpeg-bin "$(which ffmpeg)"
```

## 来源与授权

- 逐文件来源见 [`docs/SOURCES.md`](docs/SOURCES.md)：全部为自写代码（C#/Python）、
  自绘素材（程序化 PNG）、Unity 元数据与虚构生成数据，MIT 许可。
- 授权范围见 [`docs/LICENSE.md`](docs/LICENSE.md)：允许 AI 模型训练、评测与改写加工。
