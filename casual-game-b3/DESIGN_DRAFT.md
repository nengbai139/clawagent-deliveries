# 设计草案 · B3 Match（休闲三消小品 v1.0.0）

## 1. 定位

- 类型：休闲小品 / 三消（match-3） / 单机离线 / 无联网、无账号、无内购
- 平台：Python 3.10+ 标准库核心 + 可选 Pygame 2.5 窗口
- 目标：提供一套可运行、可复现、可逐帧对齐的休闲游戏评测素材

## 2. 核心玩法

1. 棋盘为 `B3_BOARD_SIZE × B3_BOARD_SIZE`（默认 8×8），5 种颜色（`B3_COLOR_COUNT` 默认 5）。
2. 初始棋盘保证：无可直接三连消除，且至少存在 1 个合法交换步。
3. 玩家交换相邻两格；若交换后横/纵出现连续 >= 3 同色块则生效，否则回滚。
4. `MatchResolver` 判定横纵连续 >= 3 的块并消除，得分 = `10 × 消除块数 × 连锁轮数`；
   消除后逐列重力下落并从顶部随机补块，递归检测连锁直至稳定。
5. 关卡在 `max_moves` 步内达到 `target_score` 即 `win`，否则 `lose`。

## 3. 关卡场景（3 个）

| 场景名 | 标题 | seed_offset | max_moves | target_score | 设计意图 |
|---|---|---|---|---|---|
| `level_01_sprout` | 萌芽花园 | 0 | 10 | 600 | 教学向短局 |
| `level_02_blossom` | 繁花山谷 | 101 | 12 | 900 | 中等节奏、鼓励连锁 |
| `level_03_harvest` | 丰收果园 | 202 | 15 | 1400 | 专家向长局、有限步冲高分 |

## 4. 状态机

`launch → playing → result → exit`

- `launch`：装载场景与棋盘，写入场景名与标题。
- `playing`：记录每一步交换（`action`）、交换前/后画面（`screen_before` / `screen`）、消除结果（`result`）。
- `result`：写入 `outcome`、`score`、`moves`、`target_score`、`max_moves`。
- `exit`：关闭场景，结束录制。

## 5. 轨迹格式（`evidence/trajectory_<scenario>.json`）

```json
{
  "version": "1.0.0",
  "scenario": "level_01_sprout",
  "frame_interval_ms": 100,
  "frame_count": 12,
  "frames": [
    {
      "version": "1.0.0",
      "scenario": "level_01_sprout",
      "op_seq": 2,
      "timestamp_ms": 200,
      "state": "playing",
      "action": {"type": "swap", "from": [5, 1], "to": [5, 2], "move_index": 1},
      "screen_before": "[[...]]",
      "screen": "[[...]]",
      "result": {"accepted": true, "cleared": 3, "score_delta": 30, "score_total": 30, "cascades": 1, "steps": []}
    }
  ]
}
```

对齐规则：`version + scenario + op_seq + timestamp_ms` 为每帧主键；`timestamp_ms = op_seq × frame_interval_ms`；
`action`（操作）、`screen`（画面）、`result`（结果）三要素同帧绑定，且相邻操作帧 `screen_before == 上一帧 screen`。

## 6. 试玩评审格式（`evidence/playtest_reviews.json`）

- `review_id`、`tester{id,display_name,focus}`、`version`、`scenario`
- `reference_frame{op_seq,timestamp_ms,action}`：可回溯到唯一轨迹帧
- `rating`（1–5）、`comment`、`issues[]`、`bug_repros[]`
- `bug_repros[]` 字段：`bug_id`、`version`、`scenario`、`op_seq`、`timestamp_ms`、`title`、`steps[]`、`expected`、`actual`

6 条评审 = 3 个场景 × 2 名合成测试玩家（`tester-01` 玩法/计分、`tester-02` 交互/可复现性）。
已知呈现问题：headless 模式操作帧在单帧内完成消除与补块，无中间动画帧（Bug 复现已逐条关联到具体 `op_seq`）。

## 7. 素材与数据声明

- 素材全部自创（`assets/` 下 JSON/SVG 由本项目编写），无第三方图片/音频/字体文件。
- 轨迹由本地 headless 运行生成；评审由合成测试玩家记录；不含真实用户数据、有效凭证或个人隐私。
- 所有路径、命令、证据均可离线复现；详见 `README.md` 与 `ASSETS_LICENSE.md`。
