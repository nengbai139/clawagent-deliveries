# DESIGN V2（定稿 · 对应 v1.0）

在 V1 基础上收敛以下四点，均可在 `game/scripts/config.gd` 中通过环境变量覆盖：

## 1. 满房拒绝与版本锁

- 房间容量上限 `B3_MAX_PLAYERS`（默认 4，范围 2–4）。
- 超出容量的连接由 `matchmaker.gd::join` 返回 `error = "room_full"`，服务端记录
  `peer_rejected` 并调用 `reject_join` RPC 后断开，客户端退出码 3（不再静默排队）。
- 版本标签 `VERSION_TAG = "v1.0"` 与 `git describe --tags` 输出一致，供评审定位。

## 2. 状态同步误差阈值

- 接收侧比较 `|remote_timestamp - local_tick|` 与 `B3_SYNC_MAX_ERROR_SECONDS`（默认 0.1 s）。
- 超过阈值 ⇒ 丢弃该帧并等待下一次 15 Hz 采样（`NetworkSync.accept_remote_state` 返回 `null`）；
  未超过 ⇒ 以 `delta × B3_SYNC_HZ` 为权重插值收敛到目标坐标。
- 远端渲染位置不做硬跳变。

## 3. 单机自检（mock 模式）

- `--mock-server` 在同进程内回环模拟两名玩家（不占用 UDP 端口），
  固定帧数 `B3_MOCK_FRAMES`（默认 120）后输出 `[B3] mock_server_ok ...` 并退出 0。
- 便于 CI / 无局域网环境复核「工程能运行」。

## 4. 参数可回滚

- 所有可调参数集中在 `config.gd`，读取 `B3_*` 环境变量；未设置时退回脚本内默认值
  （即回滚值），无需改代码，修改后重启进程生效。
