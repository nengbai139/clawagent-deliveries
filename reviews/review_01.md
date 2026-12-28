# 试玩评审 · review_01

## 元数据

- review_id: review_01
- version: 1.0.0
- scene_id: scene_01
- session_id: session_01
- player_name: 星野（虚构化名）
- severity: medium
- issue: 双目标同帧生成与临期目标缺少最后 1 秒警示，玩家难以判断哪个目标先过期，导致 #34、#51 连续漏点扣命
- steps_reproduce: 以 version=1.0.0 / scene_id=scene_01 / seed=20261228 启动一局；回放 input_log.jsonl 至 frame 298，可见 #33 与 #34 同帧生成；不点击位于 (109,400) 的 #34，至 frame 314 结束结算扣 1 条命（5→4）；再回放至 frame 454，可见 #51 位于 (336,249)，不点击至 frame 470 结束再扣 1 条命（4→3）
- evidence_frames: [298, 305, 313, 454, 462, 469]

## 玩家评价

- 结论：本局 cleared，score=3740，用时 60000ms（600 帧 / 60 秒），生成 67 个目标、命中 54 个、漏点 2 个、误触炸弹 0 个，剩余 3 条命；专家难度节奏紧凑，连击倍率反馈清晰。
- 优点：每帧生成/移动/tap 操作与画面完全对应，回放 input_log.jsonl 可复算得到同一结算；金目标 50 分与普通目标 10×combo 区分明显。

## 问题描述

- 可定位到版本与场景：version=1.0.0、scene_id=scene_01、session_id=session_01。
- 问题现象：帧 298 同帧生成的 #33 与 #34 没有先后警示；#34 在 (109,400) 停留至帧 313 画面仍无临期高亮（仅外圈颜色变暗），玩家忽略后于帧 314 结算扣命；同类现象在帧 454 的 #51 复现（4→3 条命）。
- 严重度：medium（影响可读性与容错，不阻塞通关；本局仍 cleared）。

## 复现步骤

1. 使用版本 `1.0.0`、场景 `scene_01`、种子 `20261228` 加载 `trajectory/session_01/`。
2. 对照 `trajectory/session_01/input_log.jsonl` 跳到 frame 298，确认 #33 与 #34 同帧生成（画面见 `frame_0298.png`）。
3. 不点击 (109,400) 的 #34，连续查看 `frame_0305.png`、`frame_0313.png`，帧 314 结算后生命由 5 降为 4。
4. 跳到 frame 454，查看 `frame_0454.png`、`frame_0462.png`、`frame_0469.png`；不点击 #51，帧 470 结算后生命由 4 降为 3。

## 证据帧对照

| 帧文件 | 观察点 |
| --- | --- |
| `trajectory/session_01/frame_0298.png` | 双目标波次 #33 / #34 同帧出现，HUD score=2070、lives=5 |
| `trajectory/session_01/frame_0305.png` | #34 仍在场，无临期文字提示 |
| `trajectory/session_01/frame_0313.png` | 过期前一帧 #34 仍在场 |
| `trajectory/session_01/frame_0454.png` | #51 出现，lives 已降为 4 |
| `trajectory/session_01/frame_0462.png` | #51 仍在场 |
| `trajectory/session_01/frame_0469.png` | 过期前一帧 #51 仍在场 |
