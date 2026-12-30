# 试玩评审 1

- 版本: v1.0
- 场景: 双人抢球
- 对应轨迹: TRAJECTORY.md Round 1
- 评审人: 虚构试玩者 A（合成数据，无真实个人信息）
- `git describe --tags` 校验值: v1.0

## 玩家评价

双人同机回环（`--mock-server`）1 分钟内可完成开局—移动—撞球—计分全流程；
15 Hz 状态下远端位置平滑，未见跳变。综合评分 4/5。

## 问题与 Bug 复现

### BUG-R1-01（已修复 · v1.0）满房提示缺失

- 现象（v0.9）：第 5 个连接无任何反馈，客户端一直停在连接中。
- 复现步骤（v1.0，确认已修复）：
  1. 主机：`B3_MAX_PLAYERS=4 godot --headless --path game -- --host`
  2. 用 5 个客户端依次执行：`B3_HOST=127.0.0.1 godot --headless --path game`
  3. 观察主机 stdout 第 5 个连接应出现：
     `[B3] peer_rejected peer_id=<id> reason=room_full`
     对应客户端 stdout 出现 `[B3] join_rejected reason=room_full` 并以退出码 3 结束。
- 期望：明确返回 `room_full` 并退出；实际（v1.0）：符合期望。

### ISSUE-R1-02（已知限制 · 不影响验收）无第二台主机时需 mock 模式

- 复现：单机直接 `godot --path game` 会尝试连接 `127.0.0.1:7000`，15 秒后输出
  `[B3] connect_timeout` 并以退出码 1 结束。
- 规避：单机评审使用 `--mock-server`（见 `TASK.md` §3），不占用 UDP 端口。
