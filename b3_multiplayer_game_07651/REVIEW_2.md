# 试玩评审 2

- 版本: v1.0
- 场景: 满房拒绝
- 对应轨迹: TRAJECTORY.md Round 2 / Round 3
- 评审人: 虚构试玩者 B（合成数据，无真实个人信息）
- `git describe --tags` 校验值: v1.0

## 玩家评价

边角反弹方向正确，球速稳定在 420 px/s；4 人上限与断线重连释放 slot 的行为符合
`game/drafts/DESIGN_V2.md`。综合评分 4/5。

## 问题与 Bug 复现

### BUG-R2-01（已修复 · v1.0）断线后名额未释放

- 现象（v0.8）：peer_disconnected 后 `Matchmaker.leave` 只删除字典项，未重排 slot，
  导致后续加入的 slot 出现空洞且第 5 个连接仍被 `room_full` 拒绝。
- 复现步骤（v1.0，确认已修复）：
  1. `godot --headless --path game -- --mock-server`
  2. 观察 Round 3 第 3 行对应逻辑：连接 4 个 peer → 断开 1 个 → 再连接 1 个；
     修复后 `Matchmaker.leave` 会把大于被删 slot 的编号统一减 1（见 `matchmaker.gd`），
     新连接分配到释放后的 slot。
  3. 回归测试：`python3 -m pytest -v tests/order_16663`（`test_matchmaker_room_full_and_leave`）。

### ISSUE-R2-02（设计确认 · 非缺陷）0.1 秒同步误差阈值

- 现象：网络抖动 > 0.1 s 时远端状态被丢弃，画面短暂停在上一目标点。
- 复现：`B3_SYNC_MAX_ERROR_SECONDS=0.05 godot --headless --path game -- --mock-server`
  在抖动帧上可观察到 `state_dropped`；回滚到默认 `0.1`（取消该环境变量）即恢复。
