# 设计草案 · 遗迹守卫者（Relic Guardian）

## 1. 一句话选题

2D 平台跳跃解谜：玩家扮演遗迹守卫者，在 5 个递进关卡中收集遗物、躲避陷阱，并在严苛的碰撞判定下完成通关。

## 2. 玩法

- **移动**：`A/D` 或方向键控制水平移动（`Input.GetAxisRaw("Horizontal")`）；速度上限来自 `game_config.json → player.moveSpeed`（默认 8.0）。
- **跳跃**：`Space` 起跳（`Input.GetButtonDown("Jump")`）；起跳力来自 `player.jumpForce`（默认 14.0），落地检测使用脚底 `BoxCastAll`，排除自身与 Trigger，避免空中连跳。
- **遗物拾取**：玩家与遗物距离 ≤ `gameplay.pickupRadius`（默认 0.9）即拾取；每关拾取数量达到 `relicTarget` 后过关。
- **陷阱与死亡**：玩家碰撞盒与陷阱矩形相交、或 `y < gameplay.deathY`（默认 -6.0）、或超过 `timeLimitSeconds`，立即判定失败并重试当前关卡。
- **通关**：`Level5` 全部遗物拾取后进入 `Win` 状态。

## 3. 关卡

| 关卡根节点 | 名称 | 遗物目标 | 限时（秒） | 设计要点 |
|---|---|---|---|---|
| `Level1` | 遗迹入口 | 3 | 90 | 教学：平地与三块低平台，单个陷阱 |
| `Level2` | 苔藓回廊 | 4 | 105 | 阶梯平台，两个陷阱分隔地面 |
| `Level3` | 落石天井 | 4 | 120 | 长平台 + 双侧高台，落点容错收窄 |
| `Level4` | 沉没祭坛 | 5 | 135 | 五个遗物分布在高低错落平台，三个陷阱 |
| `Level5` | 守卫者王座 | 5 | 150 | 终局：中央高台 + 两侧高台，双陷阱 |

所有关卡几何数据存于 `UnityProject/Assets/Resources/game_config.json → levels[]`；场景 `Assets/Scenes/Level1_5.unity` 保留 5 个关卡根节点，由 `LevelManager` 按 `id` 激活并生成平台/遗物/陷阱。

## 4. 试玩与轨迹口径

- 轨迹 CSV 六列：`timestamp_ms,frame_no,input_key,result,version,scene`。
- 「轨迹三要素对齐率」= 满足 `timestamp_ms` 严格递增、`frame_no` 为正且递增、`input_key` 非空的行数 / 总行数；交付样本对齐率 1.0。
- 评审记录每条必须带 `版本` 与 `场景`，且两者都能在 `History/CHANGELOG.md` 与场景根节点中找到。

## 5. 范围边界

- **做**：Unity 2022.3 LTS 2D 工程、5 个关卡、3 个核心脚本 + 配置加载、轨迹采集与 3 份样本、评审表、设计/版本/授权文档。
- **不做**：3D 内容、联网多人、真钱内购、第三方账号系统、真实玩家数据、外部依赖包。
- **修订边界**：交付后 1 轮修订，仅限启动步骤、文件路径、授权表与验收不一致处订正；不新增玩法、不更换引擎。

## 6. 数据与素材来源

- 角色、关卡、文本均为虚构原创，不引用真实人物、地理坐标或第三方素材。
- 图片/音频由 `tools/generate_assets.py` 以固定算法生成；轨迹由 `tools/generate_trajectories.py` 以固定种子生成。
- 逐文件来源与许可证见 `LICENSE.sources.md`。
