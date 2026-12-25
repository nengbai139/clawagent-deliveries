# 休闲小品 · 游玩轨迹材料（v1.0.0）

一套可运行、可复现、可追溯的「休闲小品·困难」游玩轨迹素材包：
纯前端三消游戏工程 + 2 条由真实引擎录制的 JSONL 游玩轨迹 + 逐条关联版本/场景的试玩评审与 Bug 复现 + 逐项授权表。

- 版本：`v1.0.0`（2026-12-25）
- 难度/规模：困难（3 个困难关卡，步数上限 18 / 15 / 12，目标分 900 / 1100 / 1350）
- 可供量：**2 条会话**（`trajectory/*.jsonl` 文件数 = 2）
- 技术栈：游戏工程为原生 HTML5 Canvas + ES5/ES6 JavaScript（无构建工具、无第三方库）；轨迹录制/校验工具使用 Node.js；交付校验脚本使用 Python 3 标准库。
- 来源与授权：见 [`LICENSE.md`](LICENSE.md)（代码 MIT，素材/轨迹/评审 CC0-1.0，全部允许改写与 AI 训练评测）。

## 1. 交付结构

路径以 `casual-puzzle-trajectory/` 为根：引擎与录制在 `game/game.js`，关卡定义在 `game/levels.js`，页面入口为 `game/index.html`。

```text
casual-puzzle-trajectory/
├── README.md                      # 本文件：启动、结构、版本、场景表、可供量
├── DESIGN.md                      # 设计草案：玩法/计分/关卡/轨迹设计
├── CHANGELOG.md                   # 版本历史
├── LICENSE.md                     # 来源与授权逐项表
├── game/                          # 可运行游戏工程
│   ├── index.html                 # 页面结构（Canvas 棋盘 + HUD + 结算遮罩）
│   ├── styles.css                 # 样式（响应式、无外部字体/CDN）
│   ├── game.js                    # 三消核心 / 步数 / 连击 / recordFrame / 浏览器控制器
│   ├── levels.js                  # 3 个困难关卡定义（含 scene_id、障碍格、种子）
│   └── assets/                    # 12 个原创素材：8 个 SVG + 4 个合成 WAV
├── trajectory/                    # 游玩轨迹（画面·操作·结果按时间对齐）
│   ├── session-01-easy.jsonl      # 会话 01（场景 S-H01，19 帧）
│   ├── session-02-hard.jsonl      # 会话 02（场景 S-H03，13 帧）
│   └── schema.md                  # 轨迹格式与对齐口径（字段、P95、错误率、scene 边界）
├── review/                        # 试玩评审与 Bug 复现
│   ├── review-session-01.md       # S-H01 评审（3 条，含 major 平衡问题）
│   ├── review-session-02.md       # S-H03 评审（2 条）
│   ├── bug-repro.md               # 按评审条目编号对应的复现步骤与实测输出
│   └── repro.mjs                  # 复现脚本（重放两条轨迹并输出证据）
└── tools/                         # 可复现生成工具
    ├── generate_assets.py         # 确定性生成 game/assets/ 全部素材
    └── record_trajectories.mjs    # 用真实引擎录制 2 条轨迹
```

## 2. 快速开始（陌生人可照着复核）

环境：Python 3.11+、Node.js 18+（仅测试/录制用）；浏览器 Chrome 115+ / Firefox 115+。无数据库、无密钥、无外部网络。

```bash
# ① 起静态服务器（包目录内执行）
cd casual-puzzle-trajectory
python3 -m http.server 8000
# 浏览器打开：http://127.0.0.1:8000/game/index.html

# ② 没有 Python 时的替代路径
npx serve -l 8000 .            # 然后打开 http://127.0.0.1:8000/game/index.html
# 或直接用浏览器打开 game/index.html（无构建、无模块请求，file:// 可运行）

# ③ 交付自检（包目录内执行；7 项检查，通过输出 7 passed）
python3 ../scripts/verify_deliverables.py --root .
# 等价写法（仓库根目录执行）：
python3 scripts/verify_deliverables.py --root casual-puzzle-trajectory

# ④ 轨迹可复现（从引擎重新录制并与已提交文件比对）
node tools/record_trajectories.mjs --out /tmp/trajectory-check
diff trajectory/session-01-easy.jsonl /tmp/trajectory-check/session-01-easy.jsonl
diff trajectory/session-02-hard.jsonl /tmp/trajectory-check/session-02-hard.jsonl
node review/repro.mjs                      # 重放校验 + 评审条目证据

# ⑤ 素材可复现（assets 为确定性生成）
python3 tools/generate_assets.py
```

## 3. 场景编号表（与轨迹/评审精确对应）

| scene_id | level_id | 关卡名 | 难度 | 步数上限 | 目标分 | 初始障碍格 | 随机种子 | 对应轨迹 | 对应评审 |
|---|---|---|---|---|---|---|---|---|---|
| `S-H01` | `hard-01` | 困难 1 · 暮色庭院 | hard | 18 | 900 | `(2,3),(5,4)` | 6014 | `trajectory/session-01-easy.jsonl` | `review/review-session-01.md` |
| `S-H02` | `hard-02` | 困难 2 · 霜降回廊 | hard | 15 | 1100 | `(1,1),(3,5),(6,2)` | 6079 | 未录制（可供后续会话） | — |
| `S-H03` | `hard-03` | 困难 3 · 星垂高台 | hard | 12 | 1350 | `(0,4),(2,2),(4,5),(6,1)` | 7122 | `trajectory/session-02-hard.jsonl` | `review/review-session-02.md` |

> 文件命名说明：`session-01-easy.jsonl` / `session-02-hard.jsonl` 沿用投标清单中的固定文件名；两条会话均采自上述**困难**关卡组（`S-H01` 为困难组第 1 关、`S-H03` 为最难关）。

## 4. 格式说明（详见 `trajectory/schema.md`）

- **轨迹**：JSONL，每行一帧；顶层恰好 5 字段 `frame_id, timestamp_ms, operation, result_state, scene_id`。
  三要素对齐：画面 = `result_state.board` + `screen_hash`；操作 = `operation`；结果 = `result_state`（含 `accepted/reason/score_delta/cleared/combo/status`）。
  `timestamp_ms` 严格递增；`scene_id` 与关卡表精确匹配；P95 与操作错误率口径见 `trajectory/schema.md` §5。
- **评审**：Markdown 分条，每条含 `version, scene_id, player, issue, severity, reproduce_steps`（`player` 均为虚构试玩员）。
- **Bug 复现**：`review/bug-repro.md` 按 `REV-xx-xxx` 编号逐条给出步骤、预期/实际；`review/repro.mjs` 可直接重放验证。

## 5. 实测指标（脚本输出，见 `scripts/verify_deliverables.py` 与 `review/repro.mjs`）

| 会话 | 场景 | 帧数 | P95 帧间隔 | 无效操作 | 操作错误率 | 末帧状态 |
|---|---|---|---|---|---|---|
| `session-01-easy.jsonl` | `S-H01` | 19 | 747 ms | 2 | 10.53% | `won` 910/900，余 1 步 |
| `session-02-hard.jsonl` | `S-H03` | 13 | 747 ms | 1 | 7.69% | `won` 1400/1350，余 0 步 |

## 6. 来源与授权

逐项清单见 [`LICENSE.md`](LICENSE.md)：`game/assets/` 下 12 个文件、游戏代码、轨迹、评审与文档全部列出，来源均为本项目原创，许可为 MIT（代码）/ CC0-1.0（素材与数据），全部允许改写与 AI 模型训练/评测。
