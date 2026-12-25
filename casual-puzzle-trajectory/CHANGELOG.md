# 版本历史

## v1.0.0 — 2026-12-25

### 新增

- `game/`：可运行的三消游戏工程（8×8 棋盘、6 种图块、障碍格、步数限制、连击计分、死局重排、胜负判定）。
- `game/levels.js`：3 个困难关卡 `S-H01`（18 步 / 900 分）、`S-H02`（15 步 / 1100 分）、`S-H03`（12 步 / 1350 分）。
- `game/game.js::recordFrame`：每次操作写入 `frame_id, timestamp_ms, operation, result_state, scene_id` 五字段轨迹帧。
- `trajectory/`：2 条真实引擎录制的 JSONL 会话（`session-01-easy.jsonl` 19 帧、`session-02-hard.jsonl` 13 帧）与 `schema.md` 对齐口径。
- `review/`：试玩评审 2 份（5 条评审：3 条 `minor`、1 条 `major`、1 条 `suggestion`）、`bug-repro.md` 与 `repro.mjs` 复现脚本。
- `game/assets/`：12 个原创素材（8 SVG + 4 WAV），由 `tools/generate_assets.py` 确定性生成。
- `LICENSE.md`：逐项来源/许可证/改写/AI 训练授权表。
- `tools/record_trajectories.mjs`：确定性录制脚本（`script-greedy-v1`），可逐字节复现轨迹。

### 已知问题（v1.0.0，详见 review/bug-repro.md）

- REV-01-001（minor）：点击障碍格无文字/音效提示。
- REV-01-002（minor）：无三连交换回弹无过渡动画/提示。
- REV-01-003（major）：`S-H01` 目标 900 偏紧，脚本策略第 17 步以 910 险胜。
- REV-02-001（minor）：结算遮罩未显示本局最高连击。
- REV-02-002（suggestion）：导出轨迹文件名不含版本号。
