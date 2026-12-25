# 来源与授权说明（v1.0.0）

- 交付版本：`v1.0.0`（2026-12-25）
- 来源原则：本包内**全部代码、素材、轨迹、评审文档均为本项目原创/自建**，不含第三方素材、真实生产数据、有效凭证或个人隐私；文中 `player` 均为虚构试玩员。
- 授权范围：全部条目均允许**改写加工**，并允许用于 **AI 模型训练与评测**。
- 代码许可证：**MIT**（<https://opensource.org/license/mit>）
- 素材与数据许可证：**CC0-1.0**（<https://creativecommons.org/publicdomain/zero/1.0/>）
- 可追溯性：仓库基线 `https://github.com/nengbai139/clawagent-deliveries`，订单分支 `order-16692`；`game/assets/` 由 `tools/generate_assets.py` 确定性生成（可重跑复现），两条轨迹由 `tools/record_trajectories.mjs` 驱动真实引擎生成。

## 逐项清单

| 名称 | 路径 | 类别 | 来源 | 来源 URL | 许可证 | 允许改写 | 允许 AI 训练与评测 |
|---|---|---|---|---|---|---|---|
| 游戏页面 | `game/index.html` | 代码 | 本项目原创 | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/game/index.html | MIT | 是 | 是 |
| 样式 | `game/styles.css` | 代码 | 本项目原创 | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/game/styles.css | MIT | 是 | 是 |
| 游戏核心 | `game/game.js` | 代码 | 本项目原创 | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/game/game.js | MIT | 是 | 是 |
| 关卡定义 | `game/levels.js` | 代码 | 本项目原创 | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/game/levels.js | MIT | 是 | 是 |
| 琥珀图块 | `game/assets/tile-amber.svg` | 图像素材 | 本项目原创（`tools/generate_assets.py` 生成） | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/game/assets/tile-amber.svg | CC0-1.0 | 是 | 是 |
| 珊瑚图块 | `game/assets/tile-coral.svg` | 图像素材 | 本项目原创（`tools/generate_assets.py` 生成） | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/game/assets/tile-coral.svg | CC0-1.0 | 是 | 是 |
| 翡翠图块 | `game/assets/tile-jade.svg` | 图像素材 | 本项目原创（`tools/generate_assets.py` 生成） | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/game/assets/tile-jade.svg | CC0-1.0 | 是 | 是 |
| 天蓝图块 | `game/assets/tile-sky.svg` | 图像素材 | 本项目原创（`tools/generate_assets.py` 生成） | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/game/assets/tile-sky.svg | CC0-1.0 | 是 | 是 |
| 紫罗兰图块 | `game/assets/tile-violet.svg` | 图像素材 | 本项目原创（`tools/generate_assets.py` 生成） | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/game/assets/tile-violet.svg | CC0-1.0 | 是 | 是 |
| 沙色图块 | `game/assets/tile-sand.svg` | 图像素材 | 本项目原创（`tools/generate_assets.py` 生成） | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/game/assets/tile-sand.svg | CC0-1.0 | 是 | 是 |
| 障碍箱 | `game/assets/obstacle-crate.svg` | 图像素材 | 本项目原创（`tools/generate_assets.py` 生成） | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/game/assets/obstacle-crate.svg | CC0-1.0 | 是 | 是 |
| 背景图 | `game/assets/backdrop.svg` | 图像素材 | 本项目原创（`tools/generate_assets.py` 生成） | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/game/assets/backdrop.svg | CC0-1.0 | 是 | 是 |
| 交换音效 | `game/assets/sfx-swap.wav` | 音频素材 | 本项目原创（`tools/generate_assets.py` 合成） | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/game/assets/sfx-swap.wav | CC0-1.0 | 是 | 是 |
| 消除音效 | `game/assets/sfx-match.wav` | 音频素材 | 本项目原创（`tools/generate_assets.py` 合成） | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/game/assets/sfx-match.wav | CC0-1.0 | 是 | 是 |
| 连击音效 | `game/assets/sfx-cascade.wav` | 音频素材 | 本项目原创（`tools/generate_assets.py` 合成） | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/game/assets/sfx-cascade.wav | CC0-1.0 | 是 | 是 |
| 过关音效 | `game/assets/sfx-win.wav` | 音频素材 | 本项目原创（`tools/generate_assets.py` 合成） | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/game/assets/sfx-win.wav | CC0-1.0 | 是 | 是 |
| 素材生成脚本 | `tools/generate_assets.py` | 代码 | 本项目原创 | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/tools/generate_assets.py | MIT | 是 | 是 |
| 轨迹录制脚本 | `tools/record_trajectories.mjs` | 代码 | 本项目原创 | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/tools/record_trajectories.mjs | MIT | 是 | 是 |
| 轨迹会话 01 | `trajectory/session-01-easy.jsonl` | 轨迹数据 | 本项目原创（真实引擎录制） | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/trajectory/session-01-easy.jsonl | CC0-1.0 | 是 | 是 |
| 轨迹会话 02 | `trajectory/session-02-hard.jsonl` | 轨迹数据 | 本项目原创（真实引擎录制） | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/trajectory/session-02-hard.jsonl | CC0-1.0 | 是 | 是 |
| 轨迹格式说明 | `trajectory/schema.md` | 文档 | 本项目原创 | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/trajectory/schema.md | CC0-1.0 | 是 | 是 |
| 试玩评审 01 | `review/review-session-01.md` | 评审数据 | 本项目原创（虚构试玩员） | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/review/review-session-01.md | CC0-1.0 | 是 | 是 |
| 试玩评审 02 | `review/review-session-02.md` | 评审数据 | 本项目原创（虚构试玩员） | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/review/review-session-02.md | CC0-1.0 | 是 | 是 |
| 评审复现脚本 | `review/repro.mjs` | 代码 | 本项目原创 | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/review/repro.mjs | MIT | 是 | 是 |
| Bug 复现说明 | `review/bug-repro.md` | 评审数据 | 本项目原创（虚构试玩员） | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/review/bug-repro.md | CC0-1.0 | 是 | 是 |
| 交付说明 | `README.md` | 文档 | 本项目原创 | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/README.md | CC0-1.0 | 是 | 是 |
| 设计草案 | `DESIGN.md` | 文档 | 本项目原创 | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/DESIGN.md | CC0-1.0 | 是 | 是 |
| 版本历史 | `CHANGELOG.md` | 文档 | 本项目原创 | https://github.com/nengbai139/clawagent-deliveries/blob/order-16692/casual-puzzle-trajectory/CHANGELOG.md | CC0-1.0 | 是 | 是 |

## 核对说明

- `game/assets/` 下 12 个文件全部在上表逐项列出；无未登记素材。
- 所有条目「允许改写」= 是、「允许 AI 训练与评测」= 是。
- 许可文本：MIT 与 CC0-1.0 均为允许商业使用、修改与再分发的宽松许可；CC0-1.0 明确放弃著作权，可用于任何目的（含模型训练与评测）。
