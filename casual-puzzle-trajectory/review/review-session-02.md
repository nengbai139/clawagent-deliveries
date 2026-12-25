# 试玩评审 · 会话 02（`session-02-hard.jsonl`）

- 评审版本：`v1.0.0`
- 场景：`S-H03`（关卡 `hard-03` · 星垂高台，12 步 / 目标 1350）
- 对应轨迹：`trajectory/session-02-hard.jsonl`（13 帧，末帧 `F0013`：`won`，1400/1350，最高连击 6）
- 评审对象：`game/index.html` + `game/game.js` + `game/levels.js` 的 v1.0.0 构建
- 说明：以下 `player` 均为虚构试玩员，不涉及真实个人信息。

## REV-02-001

- version: v1.0.0
- scene_id: S-H03
- player: 试玩员丙（虚构）
- issue: 过关/步数用尽结算遮罩只显示「得分 X / 目标 Y · 剩余步数 Z」，没有显示本局最高连击 `max_combo`（HUD 上的「最高连击」在遮罩覆盖后不可见），复盘必须导出轨迹才能看到。
- severity: minor
- source_frames: F0013
- reproduce_steps:
  1. 打开 `game/index.html`，关卡选择 `S-H03 · 困难 3 · 星垂高台`。
  2. 按 `trajectory/session-02-hard.jsonl` 的 `operation` 顺序完成 12 次有效交换（其中 F0006 为一次无效交换，不扣步数）。
  3. 第 12 次有效交换后触发 `won`，观察结算遮罩文字只有得分/目标/剩余步数，无最高连击。
  4. 对照 `node casual-puzzle-trajectory/review/repro.mjs` 的 `[REV-02-001]` 输出：`max_combo=6`，遮罩文案模板未包含该字段。

## REV-02-002

- version: v1.0.0
- scene_id: S-H03
- player: 试玩员丁（虚构）
- issue: 「导出本次轨迹 JSONL」的下载文件名只带 `scene_id`（`trajectory-S-H03.jsonl`），不带版本号 `v1.0.0`；同场景多版本对比时需要手工改名，建议后续文件名带版本号。
- severity: suggestion
- source_frames: F0013
- reproduce_steps:
  1. 打开 `game/index.html`，选择 `S-H03`，做任意一次交换。
  2. 点击「导出本次轨迹 JSONL」。
  3. 观察浏览器下载文件名：`trajectory-S-H03.jsonl`（无版本号）。
  4. 对照 `game/game.js` 的 `exportTrajectory()`：`link.download = 'trajectory-' + game.level.scene_id + '.jsonl'`。
