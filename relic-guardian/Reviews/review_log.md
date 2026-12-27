# 试玩评审记录（review_log）

每条评审均关联 `版本`（见 `History/CHANGELOG.md`）与 `场景`（`Assets/Scenes/Level1_5.unity` 的根节点 `Level1`..`Level5`）。
评审者均为虚构试玩账号（Player-A / Player-B / Player-C），不含真实个人信息。

| Bug 编号 | 评审者 | 版本 | 场景 | 问题描述 | 复现步骤 | 严重级别 | 状态 |
|---|---|---|---|---|---|---|---|
| BUG-001 | Player-A | v0.5.0 | Level1 | 出生点贴近平台左缘，开局静止容易滑落 | 启动 Level1，不按任何键等待 3 秒，观察角色是否坠落 | 中 | 已修复(v0.6.0) |
| BUG-002 | Player-B | v0.5.0 | Level2 | 空中连按跳跃被吞键，第二次 Jump 在落地前未生效 | 在 Level2 两平台间起跳，落地前一帧再按 Space，第二次无起跳 | 高 | 已修复(v0.6.0) |
| BUG-003 | Player-A | v0.5.0 | Level3 | 陷阱视觉高度与判定盒不一致，看起来没碰到就判失败 | 向 Level3 左侧陷阱移动，距陷阱边缘约 0.3 格时触发死亡 | 中 | 已修复(v0.6.0) |
| BUG-004 | Player-C | v0.5.0 | Level4 | 轨迹 CSV 中 Idle 行 result 列为空，三要素对齐率低于 1.0 | 进入 Level4 静止 10 秒后退出，检查 session CSV 的 result 列 | 高 | 已修复(v0.6.0) |
| BUG-005 | Player-B | v0.5.0 | Level5 | 场景根节点只有 Level1..Level4，无法进入第五关 | 打开 Assets/Scenes/Level1_5.unity，查看根节点列表缺少 Level5 | 高 | 已修复(v0.6.0) |
| BUG-006 | Player-C | v0.6.0 | Level4 | 连续拾取遗物时第 3 个音效偶发不播放 | 在 Level4 连续拾取 5 个遗物，第 3 个拾取时无 collect 音效 | 低 | 已复核 |
| BUG-007 | Player-A | v0.6.0 | Level5 | 限时超时后轨迹中未出现 fail 行 | 进入 Level5 等待 150 秒超时，退出后检查 CSV 无 fail 记录 | 中 | 已修复(v0.6.0) |
| BUG-008 | Player-B | v0.6.0 | Level1 | 修改 game_config.json 的 moveSpeed 后不重进 Play 不生效 | 修改 moveSpeed 保存后直接观察，角色速度仍为旧值 | 低 | 已复核（README 已注明需重进 Play） |
