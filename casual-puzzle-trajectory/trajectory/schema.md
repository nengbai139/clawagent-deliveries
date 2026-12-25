# 游玩轨迹格式与对齐口径（schema v1.0.0）

## 1. 文件与可供量

- 格式：JSON Lines（`.jsonl`），**每行一个合法 JSON 对象 = 一帧**（UTF-8，无 BOM，行尾 `\n`）。
- 本包可供量：**2 条会话**（与 `trajectory/*.jsonl` 实际文件数一一对应）：
  - `session-01-easy.jsonl`：场景 `S-H01`（关卡 `hard-01`，困难关卡组第 1 关），19 帧；
  - `session-02-hard.jsonl`：场景 `S-H03`（关卡 `hard-03`，困难关卡组第 3 关），13 帧。
- 文件名沿用投标清单 `session-01-easy` / `session-02-hard`；两条会话均采自 `game/levels.js` 的困难关卡片段（`difficulty: "hard"`）。
- 录制来源：`tools/record_trajectories.mjs` 调用 `game/game.js` 的真实规则与 `recordFrame()` 生成；固定种子 + 确定性策略 `script-greedy-v1`，可逐字节复现。

## 2. 帧字段（顶层恰好五个字段）

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `frame_id` | string | 是 | 会话内唯一帧号，格式 `F0001` 起递增 |
| `timestamp_ms` | integer | 是 | 相对会话开始的毫秒偏移；`>= 0`；**严格递增**（相邻两帧差 `> 0`） |
| `operation` | object | 是 | 玩家本次操作，见 §3 |
| `result_state` | object | 是 | 操作后的画面快照与结果状态，见 §4 |
| `scene_id` | string | 是 | 场景编号，必须与 `game/levels.js` 中某关的 `scene_id` **精确相等**；同一会话内保持不变 |

**任一字段缺失、类型不符，或 `timestamp_ms` 非严格递增 ⇒ 该帧判不合格。**

## 3. `operation`（操作）

| 字段 | 类型 | 说明 |
|---|---|---|
| `type` | string | 固定 `"swap"` |
| `from` | `[row, col]` | 0-based 起始格 |
| `to` | `[row, col]` | 0-based 目标格 |

- 相邻合法交换且形成三连：`result_state.accepted = true`。
- 边界/障碍/不相邻/相邻但无三连：`result_state.accepted = false`，`result_state.reason` 取 `out_of_bounds` / `obstacle` / `not_adjacent` / `no_match` / `game_over` 之一。

## 4. `result_state`（画面与结果）

`result_state` 是操作完成后的**渲染快照 + 结果**，保证「画面·操作·结果」三要素逐帧对齐。

| 字段 | 类型 | 说明 |
|---|---|---|
| `accepted` | boolean | 本次操作是否生效（无效操作也保留为一帧） |
| `reason` | string \| null | 无效原因；生效时为 `null` |
| `level_id` | string | 关卡 id（`hard-01` / `hard-02` / `hard-03`） |
| `moves_left` | integer | 剩余步数（无效操作不变） |
| `score` | integer | 当前总分 |
| `score_delta` | integer | 本次操作得分（无效操作为 0） |
| `target_score` | integer | 本关目标分 |
| `combo` | integer | 本次操作触发的连击层数（无效操作为 0） |
| `max_combo` | integer | 本局截至此帧的最高连击 |
| `cleared` | integer | 本帧消除图块总数（含连击） |
| `matched_cells` | `[[r,c], ...]` | 本帧累计被消除的格子坐标（按行列序） |
| `cascade_steps` | `[{combo, cleared, multiplier, points}]` | 每层连击明细；`multiplier = 1 + 0.5 × (combo − 1)` |
| `reshuffled` | boolean | 本次结算后是否触发死局重排（保持图块数量的重排） |
| `status` | string | `playing` / `won` / `lost` |
| `board` | `8×8` integer 数组 | 本帧画面快照：`0..5` = 六种图块，`-1` = 固定障碍格 |
| `screen_hash` | string | 画面快照哈希（8 位十六进制），算法见 §5 |

### `board` 与画面渲染的一致性

`game/game.js` 的 `drawBoard()` 只读取 `board`、`selected` 与关卡障碍；`screen_hash` 对
`board.map(row => row.join(',')).join(';') + '|' + score + '|' + moves_left + '|' + status`
做 FNV-1a 32-bit（初始值 `0x811c9dc5`，乘子 `0x01000193`，无符号 32 位，小写十六进制补足 8 位）。
校验方可用同一公式从帧内字段复算；哈希不符或引用未知图块/坐标 ⇒ 该帧判不合格。

## 5. 对齐口径

1. **三要素对齐**：`frame_id` 与 `timestamp_ms` 标识同一时刻；
   - **画面** = `result_state.board` + `screen_hash` + `score/moves_left/status`；
   - **操作** = `operation`；
   - **结果** = `result_state.accepted/reason/score_delta/cleared/combo/status`。
   三者在同一帧对象内原子写入；任一缺失或跨帧错位即判该帧不合格。
2. **状态连续性**：下一帧的 `board` 起始状态应等于上一帧的 `board` 经 `operation` 与规则结算后的结果；
   无三连的交换必须回弹（前后 `board` 相同、`moves_left` 不变、`accepted=false`）。
3. **场景边界**：`scene_id` 精确匹配关卡表；跨场景不混入同一会话。关卡切换即开始新会话。
4. **P95 帧间隔**：取相邻帧 `timestamp_ms` 差值升序排列；标准口径为「100 次帧间隔升序第 95 位」；
   实际样本不足 100 时按 nearest-rank 取第 `ceil(0.95 × N)` 位（1-based）。
5. **操作错误率**：`无效操作数 / 总操作数`，其中无效操作 = `result_state.accepted === false` 的帧。
6. **可供量计数**：`trajectory/*.jsonl` 文件数必须等于本文件与 `README.md` 声明的 2 条。

## 6. 本包实测指标

| 会话 | 场景 | 帧数 | 帧间隔数 | P95 帧间隔 (ms) | 最小/最大间隔 (ms) | 无效操作 | 操作错误率 | 末帧状态 |
|---|---|---|---|---|---|---|---|---|
| `session-01-easy.jsonl` | `S-H01` | 19 | 18 | 747 | 398 / 747 | 2 | 10.53% (2/19) | `won`，910/900 |
| `session-02-hard.jsonl` | `S-H03` | 13 | 12 | 747 | 411 / 747 | 1 | 7.69% (1/13) | `won`，1400/1350 |

## 7. 示例帧（`session-01-easy.jsonl` 第 1 帧，原样）

```jsonl
{"frame_id":"F0001","timestamp_ms":517,"operation":{"type":"swap","from":[3,4],"to":[4,4]},"result_state":{"accepted":true,"reason":null,"level_id":"hard-01","moves_left":17,"score":40,"score_delta":40,"target_score":900,"combo":1,"max_combo":1,"cleared":4,"matched_cells":[[3,2],[3,3],[3,4],[3,5]],"cascade_steps":[{"combo":1,"cleared":4,"multiplier":1,"points":40}],"reshuffled":false,"status":"playing","board":[[3,0,4,0,2,5,5,3],[3,0,1,0,3,3,0,2],[5,5,4,-1,0,2,4,4],[4,0,1,3,0,0,2,5],[4,5,3,5,2,1,5,1],[1,4,1,4,-1,3,2,0],[0,3,0,3,2,1,1,5],[2,2,3,3,4,2,0,2]],"screen_hash":"e0baee8f"},"scene_id":"S-H01"}
```
