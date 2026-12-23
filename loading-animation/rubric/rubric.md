# 验收 Rubric · Prism Orbit 加载动画（订单 11620 / #02609）

## 使用方式

评审逐行判定下表，**「是/否」列只能填「是」或「否」**；任一行填「否」即该项不达标。视觉、功能、定量三个维度都必须有判定行，缺任一维度判为不合格。最后一列同时给出本仓库参考成品的自检结论。

## 定量口径（与 `requirements/brief.md` 第 9 条一致）

| 指标 | 定义 | 采样 / 计算口径 | 达标阈值 |
|---|---|---|---|
| 动画循环时长 | `@keyframes spin` 连续两次 `animationiteration` 的间隔 | 取 3 次运行的中位数（ms） | 800 ms ≤ 中位数 ≤ 1500 ms |
| 帧间隔 P95 | `requestAnimationFrame` 相邻回调时间差 | 连续 100 次采样，升序排列取第 95 位（1-based，索引 94） | P95 ≤ 50 ms |
| 异常帧率 | 异常帧数 / 总帧数 | 异常帧 = 帧间隔 > 50 ms 或非有限值/负值；总帧 = 100 | ≤ 5% |
| 减弱动态 | 以 `prefers-reduced-motion: reduce` 命中为准 | 命中时 `animation: none` / `animation-duration: 0s`，圆弧静态可见 | 无旋转、无位移、弧线可见 |

## 判定表

| 维度 | 检查项 | 达标条件 | 判定方式 | 是/否 |
|---|---|---|---|---|
| 视觉 | 三段圆弧与轨道 | 200×200 SVG 中可见 1 条圆形轨道 + 3 段不同颜色圆弧（青 `#38bdf8` / 琥珀 `#f59e0b` / 紫 `#a78bfa`），圆弧端点圆角、无断裂 | 打开 `solution/index.html`，检查 `#spinner` 内 `.track` 与 3 个 `.segment` 节点及 computed stroke 颜色 | 是 |
| 视觉 | 深色主题与中央读数 | 页面背景为深色（亮度 < 30%），SVG 中央显示百分比数字与状态说明，文字对比清晰可读 | 目视截图并检查 `--bg-top` / `--bg-bottom` 与 `#progress-percent` 非空 | 是 |
| 视觉 | 小屏不裁剪 | 375×667 视口下 SVG 等比缩放、`scrollWidth <= innerWidth`、三段圆弧完整可见不被容器裁剪 | DevTools 切 375 宽度，检查 `@media (max-width: 500px)` 生效且无横向滚动 | 是 |
| 功能 | 自动加载与文案切换 | 首屏自动从 0% 走到 100% 并显示「加载完成」；耗时超过 2 秒时状态文案出现「仍在加载，请稍候…」 | 打开页面观察 `data-state` 由 `loading` 变 `complete`，且 2 秒后 `#status-text` 含「仍在加载」 | 是 |
| 功能 | 重播按钮 | 点击 `#replay-btn` 后进度归零、`data-state` 回到 `loading` 并重新播放到 100%，可重复触发 | 点击按钮后读取 `#progress-percent` 与 `#loading-overlay` 的 `data-state` | 是 |
| 功能 | 减弱动态开关与无障碍 | 系统 `prefers-reduced-motion: reduce` 命中时初始 `aria-pressed="true"` 且静止；点击 `#toggle-motion-btn` 可切换 `aria-pressed` 与 `html[data-reduced-motion]`，按钮有键盘焦点样式 | 模拟 reduce 媒体特性后刷新页面，再点击开关检查 `aria-pressed` 与 `data-reduced-motion` 同步 | 是 |
| 定量 | 动画循环时长 | 3 次运行循环时长中位数落在 800–1500 ms；参考成品 `--spin-duration: 900ms` | 监听 `#rotor` 的 `animationiteration` 取 3 次间隔中位数，或读取页面 `#metric-loop` | 是 |
| 定量 | 帧间隔 P95 | P95 ≤ 50 ms（100 次 rAF 间隔升序第 95 位，1-based） | 页面自动运行 `collectFrameStats()` 并显示在 `#metric-p95`，读取数值 | 是 |
| 定量 | 异常帧率 | 异常帧率（异常帧数 / 总帧数）≤ 5% | 页面自动运行 `collectFrameStats()` 并显示在 `#metric-error`，读取数值 | 是 |

## 参考成品自检结论

- 视觉 3 项、功能 3 项、定量 3 项，共 9 行判定均为「是」。
- 定量指标由 `solution/animation.js` 的 `computeFrameStats()` 计算；页面打开后 `#metric-loop` / `#metric-p95` / `#metric-error` 实时显示实测值。
- 盲测时若候选作品在任一维度出现「否」，即判该作品不达标；不得以主观描述替代本表的数值阈值。
