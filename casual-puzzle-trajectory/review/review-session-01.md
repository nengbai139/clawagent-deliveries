# 试玩评审 · 会话 01（`session-01-easy.jsonl`）

- 评审版本：`v1.0.0`
- 场景：`S-H01`（关卡 `hard-01` · 暮色庭院，18 步 / 目标 900）
- 对应轨迹：`trajectory/session-01-easy.jsonl`（19 帧，末帧 `F0019`：`won`，910/900）
- 评审对象：`game/index.html` + `game/game.js` + `game/levels.js` 的 v1.0.0 构建
- 说明：以下 `player` 均为虚构试玩员，不涉及真实个人信息。

## REV-01-001

- version: v1.0.0
- scene_id: S-H01
- player: 试玩员甲（虚构）
- issue: 点击障碍箱 (2,3) 时只清空当前选中高亮，没有任何文字提示或音效反馈，也没有写入轨迹帧，玩家容易误以为点击丢失。
- severity: minor
- source_frames: 无（v1.0.0 点击障碍格不产生轨迹帧）
- reproduce_steps:
  1. 打开 `game/index.html`，关卡选择 `S-H01 · 困难 1 · 暮色庭院`。
  2. 点击任一普通图块，例如 (0,0)，使其出现黄色选中框。
  3. 点击障碍箱 (2,3)（第 3 行第 4 列）。
  4. 观察：选中框消失，HUD 与页面均无文字/音效提示，`frame-count` 不增加。

## REV-01-002

- version: v1.0.0
- scene_id: S-H01
- player: 试玩员乙（虚构）
- issue: 相邻但不会形成三连的交换没有回弹动画或说明，盘面只是瞬间恢复；轨迹里记为一帧 `accepted=false, reason=no_match`，与有效操作的视觉差异过小。
- severity: minor
- source_frames: F0004
- reproduce_steps:
  1. 打开 `game/index.html`，选择 `S-H01`。
  2. 依次执行 `trajectory/session-01-easy.jsonl` 的 F0001–F0003 三次交换。
  3. 点击 (0,0) 再点击 (0,1)（即 F0004 的 `operation`）。
  4. 观察：棋盘瞬间恢复原状、剩余步数不变；`node review/repro.mjs` 会打印 `F0004 accepted=false reason=no_match` 且与 F0003 盘面相同。

## REV-01-003

- version: v1.0.0
- scene_id: S-H01
- player: 试玩员甲（虚构）
- issue: 困难 1 目标 900 偏紧：在固定种子 6014 下，按 `script-greedy-v1` 策略（每步选立即消除最多的交换）直到第 17 次有效操作才达到 900（910 分，仅余 1 步），容错空间只有 10 分，对首次接触的玩家偏难。
- severity: major
- source_frames: F0019
- reproduce_steps:
  1. 在仓库根目录执行 `node casual-puzzle-trajectory/review/repro.mjs`。
  2. 查看 `[REV-01-003]` 输出：`status=won score=910 target=900 moves_left=1 effective_moves=17 invalid_ops=2`。
  3. 或手工按 `trajectory/session-01-easy.jsonl` 中 17 帧 `accepted=true` 的操作顺序在浏览器复现。
