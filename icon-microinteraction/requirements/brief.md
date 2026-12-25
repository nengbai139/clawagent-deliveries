# 原始需求 · 图标微交互（任务 #02703）

> 题型：Visual Coding（SVG 与动画）· 场景：图标微交互 · 难度：专家
> 以下为虚构委托需求，不含真实业务数据、账号或隐私。

## 1. 委托背景

某 SaaS 控制台的工具栏设计系统需要一组四个图标按钮：通知铃铛、收藏爱心、
评星、发送。设计团队只接受纯前端实现：SVG 图标 + CSS 动效 + 原生 JavaScript，
不允许框架、构建工具、CDN 或外部字体。组件需要同时满足鼠标、触控与键盘操作，
并在系统开启「减缓动态」时退化为无动画但状态仍可达。

## 2. 多轮演进需求

- **第 1 轮（渲染与悬停）**：四个图标取自 `assets/icons.svg` 的
  `icon-bell` / `icon-heart` / `icon-star` / `icon-send`，按参考图
  `assets/reference.png` 排成一行四张卡片。鼠标移入或键盘聚焦时高亮变色。
- **第 2 轮（点击缩放与切换）**：短按（按下到释放 < 450ms）播放按下缩放并切换
  选中状态（`aria-pressed` 同步）；长按释放不得误触发点击。
- **第 3 轮（长按回弹）**：按住达到 450ms 触发长按：播放 600ms 回弹并把该图标
  状态复位（选中置为否），同时通过 `aria-live` 播报。按住期间滑出或按 Esc
  必须在 450ms 前取消，取消后既不点击也不回弹。
- **第 4 轮（减缓动态、错误态与键盘可达）**：命中
  `prefers-reduced-motion: reduce` 时停止全部动画/过渡（状态仍可达）；动作回调
  抛错时进入 `error` 状态，显示抖动与提示，记录 `performance.mark`，800ms 后
  自动恢复；页面不得发起任何外部网络请求，正常路径不得产生控制台异常。

## 3. 编号需求（逐条可验收）

| 编号 | 需求 |
|---|---|
| R1 | 页面加载后 4 个图标（bell / heart / star / send）均可见，引用 `assets/icons.svg` 的对应 symbol，最小点击区 48×48，带中文 `aria-label`。 |
| R2 | 悬停：`pointerenter` 或键盘聚焦进入 `data-state="hover"`，图标描边变为该图标高亮色，过渡时长 180ms；`pointerleave` / 失焦回到 `idle`。 |
| R3 | 点击缩放与切换：`pointerdown` 进入 `active`，`transform: scale(0.90)`，缩放时长 220ms；短按（释放时按住时长 < 450ms）切换 `data-selected` 与 `aria-pressed`；长按释放不得切换。 |
| R4 | 长按回弹：按住持续 ≥ 450ms 进入 `longpress`，播放 600ms 回弹（1 → 1.12 → 0.96 → 1），将选中状态复位为否并播报；总时长标称 450+600=1050ms。 |
| R5 | 取消：按压期间 `pointerleave`、`pointercancel` 或 `Escape` 在 450ms 前触发时回到 `idle`/`hover`，不触发 `click` 与 `longpress`，无回弹。 |
| R6 | 键盘：Tab 可聚焦并显示焦点环；`Enter`/`Space` 等价一次短按切换；`Escape` 取消按压。 |
| R7 | 减缓动态：`prefers-reduced-motion: reduce` 命中时 `animation: none`、过渡 ≤ 0.01ms，页面标记 `html[data-reduced-motion="true"]`；长按阈值仍为 450ms，但回弹不等待（0ms）。 |
| R8 | 错误态：动作回调抛错时进入 `error`，`data-state="error"`，抖动 300ms，`aria-live` 出现非空提示，写入 `performance.mark("icon-micro:error:<id>")`，800ms 后恢复到 `hover`/`idle`；正常路径错误数为 0。 |
| R9 | 离线与性能：无外链/CDN/构建；长按总时长 3 次运行中位数 ≥ 600ms，连续 100 帧间隔升序第 95 位 P95 ≤ 1200ms，错误率=异常帧数/总帧数=0。 |
| R10 | 可配置：时间阈值集中在 `solution/interactions.js` 的 `CONFIG`，视觉时长/缩放集中在 `solution/styles.css` 的 `:root` 变量；改后刷新即生效，无需构建或重启。 |

## 4. 输入素材

| 文件 | 用途 |
|---|---|
| `assets/reference.png` | 960×540 静态参考图：四张卡片、四图标、状态标注（悬停 / 激活 / 长按 / 选中）。 |
| `assets/icons.svg` | 4 个自绘线性图标 symbol（viewBox 24×24），配色由 `currentColor` 继承。 |
| `assets/LICENSE.assets.md` | 素材来源、许可证、是否允许改写与用于训练。 |

## 5. 边界与不做

- 浏览器基线：Chrome 115+ / Firefox 115+；无后端、无登录、无数据库、无真实数据。
- 不做视频或动效源文件、不做多语言、不做框架迁移、不接入真实推送。
- 直接双击打开 `solution/index.html` 时，由于浏览器限制外部 SVG `<use>`，
  页面通过内置兜底 symbol 自动切换引用；静态服务器为首选启动方式。
