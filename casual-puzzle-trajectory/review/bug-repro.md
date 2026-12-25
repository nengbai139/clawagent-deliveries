# Bug 复现与评审条目对应（v1.0.0）

- 适用版本：`v1.0.0`
- 对应评审：`review/review-session-01.md`（`S-H01` / `session-01-easy.jsonl`）、`review/review-session-02.md`（`S-H03` / `session-02-hard.jsonl`）
- 复现脚本：`review/repro.mjs`（仅依赖 Node.js，内置重放校验）
- 复现命令（仓库根目录或包目录均可）：

```bash
node casual-puzzle-trajectory/review/repro.mjs
```

脚本会把两条轨迹逐帧重放进 `game/game.js` 的 v1.0.0 引擎，并打印每条评审对应的可复核数字。

## 复现环境与原始输出

- 运行环境：Node.js v26.13.1，Linux；游戏为纯前端静态工程，无第三方依赖。
- 原始输出（2026-12-25 实测）：

```text
[REV-01-001] {"obstacle_cell":[2,3],"obstacle_branch_has_feedback":false,"frames_recorded_on_obstacle_click":0}
[REV-01-002] {"frame":"F0004","accepted":false,"reason":"no_match","board_unchanged":true}
[REV-01-003] {"scene_id":"S-H01","status":"won","score":910,"target":900,"margin":10,"moves_left":1,"effective_moves":17,"invalid_ops":2,"max_combo":3}
[REV-02-001] {"scene_id":"S-H03","status":"won","score":1400,"max_combo":6,"overlay_detail_example":"得分 1400 / 目标 1350 · 剩余步数 0","overlay_has_max_combo":false}
[REV-02-002] {"scene_id":"S-H03","export_filename":"trajectory-S-H03.jsonl","filename_has_version":false}
[REPLAY] {"session_01_frames":19,"session_02_frames":13,"replay_matches":true}
```

## REV-01-001（minor · `S-H01`）

- 现象：点击障碍箱 (2,3) 只清空选中框，无提示、无音效、不写轨迹帧。
- 复现步骤：
  1. 启动静态服务器并打开 `game/index.html`：`cd casual-puzzle-trajectory && python3 -m http.server 8000`，浏览器访问 `http://127.0.0.1:8000/game/index.html`。
  2. 关卡选择 `S-H01 · 困难 1 · 暮色庭院`。
  3. 点击 (0,0) 选中，再点击障碍箱 (2,3)。
  4. 观察 HUD 与「轨迹帧数」：无提示文字/音效，帧数不变。
- 预期：给出「障碍格不可交换」提示或抖动反馈。
- 实际：静默清空选中态（`game.js` 的 `handleClick` 障碍分支仅 `selected = null; refresh(); return;`；`repro.mjs` 检查 `obstacle_branch_has_feedback=false`）。
- 状态：v1.0.0 已知问题（未修复）。

## REV-01-002（minor · `S-H01`）

- 现象：相邻但无三连的交换瞬间回弹，无动画/文案，仅轨迹记一帧 `accepted=false`。
- 复现步骤：
  1. 打开 `game/index.html`，选择 `S-H01`。
  2. 按 `trajectory/session-01-easy.jsonl` 执行 F0001–F0003 的交换。
  3. 点击 (0,0) → (0,1)（F0004 的 `operation`）。
  4. 观察：盘面立即恢复、剩余步数不变；`node review/repro.mjs` 输出 `F0004 accepted=false reason=no_match board_unchanged=true`。
- 预期：回弹有可感知的过渡动画或「无法消除」提示。
- 实际：无过渡，仅静默恢复（`repro.mjs` 已逐帧校验 F0004 前后盘面一致）。
- 状态：v1.0.0 已知问题（未修复）。

## REV-01-003（major · `S-H01`）

- 现象：困难 1 目标分 900 偏紧，固定种子 6014 下脚本策略第 17 次有效操作才以 910 分险胜（余 1 步，容错 10 分）。
- 复现步骤：
  1. 在仓库根目录执行 `node casual-puzzle-trajectory/review/repro.mjs`。
  2. 查看 `[REV-01-003]`：`status=won score=910 target=900 margin=10 moves_left=1 effective_moves=17 invalid_ops=2 max_combo=3`。
  3. 或在浏览器逐帧按 `trajectory/session-01-easy.jsonl` 的 17 次有效交换复现。
- 预期：困难关卡也保留至少 1–2 步容错。
- 实际：仅余 1 步，且需按最优即时消除策略才可过关。
- 状态：v1.0.0 已知平衡问题（数值保持与轨迹 `F0019` 一致，留待后续版本调整）。

## REV-02-001（minor · `S-H03`）

- 现象：结算遮罩只显示得分/目标/剩余步数，不显示本局最高连击 `max_combo`。
- 复现步骤：
  1. 打开 `game/index.html`，选择 `S-H03 · 困难 3 · 星垂高台`。
  2. 按 `trajectory/session-02-hard.jsonl` 的 `operation` 完成 12 次有效交换（F0006 为无效交换，不扣步数）。
  3. 触发 `won` 后观察结算遮罩文案。
  4. 对照 `node review/repro.mjs` 的 `[REV-02-001]`：`max_combo=6`，而遮罩示例文案为「得分 1400 / 目标 1350 · 剩余步数 0」。
- 预期：遮罩补充「最高连击 6」。
- 实际：`overlay_has_max_combo=false`。
- 状态：v1.0.0 已知问题（未修复）。

## REV-02-002（suggestion · `S-H03`）

- 现象：导出文件名仅 `trajectory-S-H03.jsonl`，不含版本号 `v1.0.0`。
- 复现步骤：
  1. 打开 `game/index.html`，选择 `S-H03`，做任意一次交换。
  2. 点击「导出本次轨迹 JSONL」。
  3. 观察下载文件名：`trajectory-S-H03.jsonl`。
  4. 对照 `game/game.js::exportTrajectory()`：`link.download = 'trajectory-' + game.level.scene_id + '.jsonl'`；`repro.mjs` 输出 `filename_has_version=false`。
- 预期：文件名包含 `v1.0.0` 便于多版本并排对比。
- 实际：不含版本号。
- 状态：v1.0.0 建议项（未改）。
