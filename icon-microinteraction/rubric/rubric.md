# 验收 rubric · 图标微交互（任务 #02703）

- 适用成品：`solution/index.html` + `solution/styles.css` + `solution/interactions.js`。
- 判定单位：每条为二元判定，符合「达标条件」填 **是**，否则填 **否**；任一条为否即整题不通过。
- 维度：视觉（V）、功能（F）、定量（Q）；每条都对应 `requirements/brief.md` 的编号需求。
- 结果列在评审时填写 `是/否`（本表交付时保留判定位，不预填结论）。

## 1. 视觉维度

| 维度 | 编号 | 对应需求 | 达标条件（是/否可判定） | 判定方式 | 达标（是/否） |
|---|---|---|---|---|---|
| 视觉 | V1 | R1 | 1440×900 视口下四张卡片一行排列，4 个图标全部完整可见，无裁切、无重叠、无横向滚动。 | 打开 `http://127.0.0.1:8000/solution/`，截图并核对 `document.querySelectorAll('.icon-tile').length === 4` 且 `scrollWidth <= innerWidth`。 | 是/否 |
| 视觉 | V2 | R2 | 悬停时图标描边颜色变为该图标高亮色（bell `#38bdf8` / heart `#fb7185` / star `#fbbf24` / send `#34d399`），且与背景对比度 ≥ 4.5:1。 | 悬停后读 `getComputedStyle` 的 `color` 与 `data-state`；按 WCAG 对比度公式计算。 | 是/否 |
| 视觉 | V3 | R3 | `data-state="active"` 时图标容器 `transform` 为 `scale(0.90)`，允许 ±0.02 误差。 | 按住后读 `.icon-wrap` 的 computed `transform` 矩阵，`a` 与 `d` 在 `[0.88, 0.92]`。 | 是/否 |
| 视觉 | V4 | R4 | `data-state="longpress"` 时回弹峰值缩放 ≥ 1.08 且在 600ms ± 60ms 内回到 1.00，过程无跳变到负缩放。 | 用 DevTools Animations / `getAnimations()` 读关键帧与总时长，检查 `--bounce-peak` ≥ 1.08。 | 是/否 |
| 视觉 | V5 | R7 | 模拟 `prefers-reduced-motion: reduce` 后 `animation-name` 为 `none`、`transition-duration` ≤ 0.01ms，图标无位移/缩放。 | DevTools Rendering 模拟该媒体特性，读 computed style 与 `html[data-reduced-motion]`。 | 是/否 |

## 2. 功能维度

| 维度 | 编号 | 对应需求 | 达标条件（是/否可判定） | 判定方式 | 达标（是/否） |
|---|---|---|---|---|---|
| 功能 | F1 | R1 | `assets/icons.svg` 含 `icon-bell`、`icon-heart`、`icon-star`、`icon-send` 四个 symbol；页面 4 个按钮各有唯一 `data-icon-id` 与非空 `aria-label`，并引用对应外部 `<use>`。 | 解析 SVG 与 DOM；静态服务器请求 `/assets/icons.svg` 返回 200。 | 是/否 |
| 功能 | F2 | R2 | `pointerenter` 后 `data-state` 由 `idle` 变 `hover`；`pointerleave` 后回 `idle`（失焦/移出均成立）。 | 触发事件后读 `data-state`；见 `test_brief_to_behavior`。 | 是/否 |
| 功能 | F3 | R3 | 短按（按住 < 450ms）释放后 `data-selected` 与 `aria-pressed` 同时翻转，并在 220ms 内回到 `hover`/`idle`；无 `longpress` 事件。 | 按住 200ms 释放，检查 `data-selected`、`aria-pressed` 与事件序列。 | 是/否 |
| 功能 | F4 | R4 | 按住 ≥ 450ms 进入 `longpress`，将 `data-selected` 复位为 `false` 并播放 600ms 回弹；此后松开不产生 `click` 事件、不翻转选中。 | 按住 450ms 观察 `longpress`，500ms 松开后查事件序列无 `click`。 | 是/否 |
| 功能 | F5 | R5 | 450ms 前发生 `pointerleave`、`pointercancel` 或 `Escape` 时回 `idle`/`hover`，事件序列无 `click`、无 `longpress`、无 `bounceEnd`。 | 按住 449ms 触发取消，检查事件序列与状态。 | 是/否 |
| 功能 | F6 | R6 | Tab 聚焦有可见焦点环；`Enter`/`Space` 等价一次短按切换；`Escape` 取消当前按压。 | 键盘操作后读 `data-selected` 与焦点样式。 | 是/否 |
| 功能 | F7 | R8 | 动作回调抛错时进入 `error`、`aria-live` 文本非空、`performance.mark` 含 `icon-micro:error:<id>`，800ms ± 100ms 后恢复到 `hover`/`idle`；正常路径 `errorCount === 0`。 | `window.IconMicroApp.triggerError('heart')`，读 `data-state`、`#state-readout`、`performance.getEntriesByType('mark')`。 | 是/否 |
| 功能 | F8 | R9 | 页面加载不发起任何外部网络请求（`http://`/`https://` 资源数为 0），本地资源全部 200，正常交互无控制台异常（error 数 = 0）。 | 静态服务器 + 浏览器 Network/Console；见 `test_static_server_no_console_error`。 | 是/否 |

## 3. 定量维度

口径固定：交互总时长取 3 次运行中位数；P95 取 100 帧间隔升序第 95 位
（0-based 索引 `ceil(0.95×100)-1 = 94`）；错误率 = 异常帧数 / 总帧数，异常帧定义为
帧间隔 > 1200ms 或状态机抛错；样本在**默认（非 reduced-motion）模式**采集。

| 维度 | 编号 | 对应需求 | 达标条件（是/否可判定） | 判定方式 | 达标（是/否） |
|---|---|---|---|---|---|
| 定量 | Q1 | R4/R9 | 长按回弹交互总时长（pointerdown 到 bounceEnd）3 次运行的中位数 ≥ 600ms（标称 1050ms）。 | `node scripts/measure_interaction.js --json` 读 `longPressMedianMs`；Python 复核 `median([t1,t2,t3])`。 | 是/否 |
| 定量 | Q2 | R9 | 连续 100 帧间隔升序第 95 位 P95 ≤ 1200ms。 | `measure_interaction.js` 采集 100 帧，`sorted[94] <= 1200`；见 `test_quantitative_thresholds`。 | 是/否 |
| 定量 | Q3 | R8/R9 | 错误率 = 异常帧数 / 总帧数 = 0（分子分母均以 100 帧样本计）。 | `measure_interaction.js` 输出 `errorRate === 0` 且 `abnormalFrames === 0`。 | 是/否 |
| 定量 | Q4 | R3 | 短按释放到 `data-selected` 翻转的延迟 ≤ 50ms（实现为同一事件循环内同步翻转）。 | 状态机 `click` 事件与 selected 变化在同一帧；见 `test_brief_to_behavior`。 | 是/否 |
| 定量 | Q5 | R9/R10 | 阈值全部来自 `CONFIG` / CSS 变量：隔离后的 `IconStateMachine` 方法体内不出现 `450`/`600`/`800`/`220` 四个字面量，CSS 关键属性使用 `var(--duration-*)` / `var(--scale-active)`。 | 正则隔离类方法体做等价 AST 扫描；见 `test_quantitative_thresholds`。 | 是/否 |

## 4. 通过规则

- 视觉 V1–V5、功能 F1–F8、定量 Q1–Q5 全部为「是」⇒ 通过；任一为「否」⇒ 不通过并记录编号。
- 素材授权另见 `assets/LICENSE.assets.md`：每项素材须满足「可改写=是」且「可用于训练=是」。
