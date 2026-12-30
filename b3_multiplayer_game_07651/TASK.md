# B3 可运行游戏工程 · 多人联机 · #07651

## 1. 交付结构与格式说明

```text
b3_multiplayer_game_07651/
├── TASK.md                  # 本文件：结构/格式、启动步骤、参数表、验收判据
├── DISCLOSURE.md            # 可供量披露（1 套工程 / 10 个提交 / 3 局轨迹 / 2 份评审 / 2 份草案）
├── SOURCES.md               # 逐文件来源清单（全部自建虚构）
├── LICENSE.md               # MIT（代码）+ CC BY 4.0（素材/文档），覆盖 AI 训练与改写
├── TRAJECTORY.md            # 3 局游玩轨迹：画面/操作/结果时间戳对齐（≤ 0.5 s）
├── REVIEW_1.md              # 试玩评审 1（版本 v1.0 · 场景：双人抢球）
├── REVIEW_2.md              # 试玩评审 2（版本 v1.0 · 场景：满房拒绝）
├── game_history.bundle      # 10 个提交 + 标签 v0.1..v1.0 的 git bundle
├── scripts/
│   ├── verify_delivery.py   # 交付自检脚本（8 项检查，可选启动 Godot 4.3 实测）
│   └── restore_game_git.py  # 从 game_history.bundle 还原 game/.git
└── game/                    # Godot 4.3 工程
    ├── project.godot        # 主场景 res://main.tscn，GL Compatibility
    ├── main.tscn            # 根节点 Node2D，挂载 scripts/server.gd
    ├── icon.svg
    ├── scripts/
    │   ├── config.gd        # 所有可调参数的唯一载体（读取 B3_* 环境变量）
    │   ├── server.gd        # ENet 主机/客户端入口 + --mock-server 单机回环
    │   ├── player.gd        # 本地输入立即移动、15 Hz 上报、远端插值、15 s 连接超时
    │   ├── matchmaker.gd    # 最多 4 人、按加入顺序分配出生点、满房返回 room_full
    │   ├── ball.gd          # 球体反弹与带时间戳计分事件
    │   └── network_sync.gd  # 状态时间戳对齐（误差 > 0.1 s 丢弃重采样）
    ├── assets/
    │   ├── fonts/           # 仅说明文件（使用 Godot 内置字体，无第三方字体）
    │   ├── sprites/         # player.svg / ball.svg / arena.svg（自建虚构）
    │   ├── audio/           # connect.wav / bounce.wav / score.wav（脚本合成）
    │   └── screenshots/     # r1_001.png .. r3_003.png（脚本生成，TRAJECTORY 引用）
    └── drafts/
        ├── DESIGN_V1.md     # 设计草案 V1（v0.1）
        └── DESIGN_V2.md     # 设计草案 V2（v1.0 定稿）
```

格式说明：全部文本文件为 UTF-8；轨迹与评审为 Markdown 表格；游戏工程为标准 Godot 4.3 文本资源
（`project.godot` / `.tscn` / `.gd`）；版本历史为标准 git bundle，可用 `git clone` 还原。

## 2. 依赖与版本

- Godot **4.3**（含 headless 能力即可；`gl_compatibility` 渲染器）
- Git ≥ 2.42（还原版本历史用）
- Python ≥ 3.11（仅自检脚本与测试用，无第三方依赖）

## 3. 启动命令与联机步骤

### 3.1 单机回环（无第二实例 / 无网络，推荐评审先跑）

```bash
godot --headless --path game --quit-after 600 -- --mock-server
```

期望 stdout 含：

```text
[B3] mock_server_start players=2 tick_hz=15
[B3] score scorer=1 timestamp=...
[B3] mock_server_ok frames=120 events=3 sync_error_seconds=0.0000 version=v1.0
```

进程在 120 帧后自动退出，退出码 0。

### 3.2 局域网联机（同一台机器开两个实例也可）

主机的实例监听 UDP **7000** 端口（与 `TASK.md` 连接串、`config.gd` 默认值、测试断言一致）：

```bash
# 主机（实例 1）
godot --path game -- --host
# 客户端（实例 2；默认连接 127.0.0.1:7000，可用 B3_HOST 指定局域网 IP）
godot --path game
# 其余客户端（最多 4 人：主机 + 3 客户端；第 5 个连接收到 room_full 并以退出码 3 结束）
B3_HOST=192.168.1.20 godot --path game
```

操作：`W/A/S/D` 或方向键移动。主机 stdout 应依次出现
`[B3] server_listen port=7000 max_players=4` 与 `[B3] peer_connected peer_id=<id> slot=<n>`；
客户端 15 秒内出现 `[B3] peer_connected peer_id=<id>` 即联机成功。

### 3.3 版本历史还原与版本核对

```bash
python3 scripts/restore_game_git.py --dest /tmp/b3-game-git
git -C /tmp/b3-game-git describe --tags      # -> v1.0
git -C /tmp/b3-game-git rev-list --count HEAD # -> 10
# 或就地还原（会在 game/ 下创建 .git，交付仓库本身不跟踪它）：
python3 scripts/restore_game_git.py --in-place
git -C game describe --tags                  # -> v1.0
```

### 3.4 交付自检

在仓库根目录执行：

```bash
python3 scripts/verify_delivery.py --root ./b3_multiplayer_game_07651 --godot /usr/local/bin/godot
```

共 8 项核心检查（文件树、工程结构/无硬编码、可供量、轨迹对齐、版本与评审一致、
来源覆盖、授权与隐私）；若 `--godot` 指向可执行的 Godot 4.3，会额外实际启动 mock 模式验证
工程可运行（未安装 Godot 时打印 `[SKIP] godot_runtime`，不判失败）。

## 4. 参数与配置载体（无硬编码）

所有可调参数只在 `game/scripts/config.gd` 中定义默认值，并通过 `OS.get_environment("B3_*")`
在进程启动时读取；其余脚本一律引用 `GameConfig.*()`，不写字面量默认值（由自检脚本静态扫描证明：
`7000`、`0.1`、`15.0`、`4` 等默认值仅出现在 `config.gd`）。
修改环境变量后**重启进程**生效；**回滚**＝取消该环境变量（或显式置回默认值），无需改代码。

| 环境变量 | 默认值（回滚值） | 作用 | 载体 |
|---|---|---|---|
| `B3_PORT` | `7000` | ENet UDP 监听/连接端口（文档连接串同为 7000） | `config.gd::port` / `server.gd` |
| `B3_HOST` | `127.0.0.1` | 客户端连接主机地址 | `config.gd::host` / `server.gd` |
| `B3_MAX_PLAYERS` | `4` | 房间上限（钳制 2–4，超出返回 `room_full`） | `config.gd::max_players` / `matchmaker.gd` |
| `B3_SYNC_HZ` | `15` | 位置上报与插值频率（Hz，钳制 1–60） | `config.gd::sync_hz` / `player.gd` |
| `B3_SYNC_MAX_ERROR_SECONDS` | `0.1` | 状态时间戳允许误差（秒），超过即丢弃重采样 | `config.gd::sync_max_error_seconds` / `network_sync.gd` |
| `B3_CONNECT_TIMEOUT_SECONDS` | `15` | 客户端连接超时（秒），超时退出码 1 | `config.gd::connect_timeout_seconds` / `player.gd`、`server.gd` |
| `B3_BALL_SPEED` | `420` | 球初速度（px/s） | `config.gd::ball_speed` / `ball.gd` |
| `B3_MOCK_FRAMES` | `120` | mock 模式自动退出前帧数 | `config.gd::mock_frames` / `server.gd` |

启动参数（命令行，非持久化）：`--host` / `--server` 主机模式；缺省为客户端模式；
`--mock-server` 单机回环；`--quit-after <帧>` 为 Godot 自带参数。回滚即不带该参数。

## 5. 验收判据（与验收标准对应）

1. **材料与结构/格式说明**：本文件 §1 + `game/` 工程 + `scripts/verify_delivery.py`。
2. **工程能运行 / 轨迹三要素可对齐 / 评审可定位版本场景**：
   - 工程：`--mock-server` 输出 `mock_server_ok` 且退出码 0（Godot 4.3 实测）；
   - 轨迹：`TRAJECTORY.md` 每行三项时间戳两两差值 ≤ 0.5 s（实测最大 0.20 s），截图文件存在且为 PNG；
   - 评审：`REVIEW_1.md` / `REVIEW_2.md` 头部 `版本: v1.0` 与 bundle `git describe --tags` 一致，
     `场景:` 出现在 `TRAJECTORY.md` 的 Round 标题中。
3. **可供量**：`DISCLOSURE.md` 逐项数量与目录实际清点一致。
4. **来源与授权**：`SOURCES.md` 覆盖交付目录全部文件；`LICENSE.md` 为 MIT + CC BY 4.0，
   明确覆盖 AI 模型训练与评测及改写加工；无真实数据、无有效凭证、无个人隐私。
