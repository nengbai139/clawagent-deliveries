# 参考成品构建与运行说明（任务 #02703）

## 1. 技术栈

- 运行：纯静态 HTML5 + CSS3 + 原生 JavaScript（ES2020），SVG 图标，无框架、无构建、无 npm 依赖。
- 测试：Python 3.10+ 与 pytest ≥ 8.0（仅 `scripts/test_delivery.py` 使用）。
- 浏览器基线：Chrome 115+ / Firefox 115+。

## 2. 快速开始（首选：Python 静态服务器）

在 `icon-microinteraction/` 目录执行（端口必须为 8000，与下文 URL 一致）：

```bash
cd icon-microinteraction
python3 -m http.server 8000 --bind 127.0.0.1
```

浏览器打开：<http://127.0.0.1:8000/solution/>

### 替代启动路径

1. Node：`npx serve .`，然后打开 `http://127.0.0.1:3000/solution/`（端口以 `npx serve` 输出为准）。
2. 直接双击打开 `solution/index.html`（`file://`）：
   外部 `<use href="../assets/icons.svg#...">` 在 `file://` 下受浏览器限制，
   `interactions.js` 会自动切换到 `index.html` 内置的 `#local-icon-*` 兜底 symbol。

## 3. 跑交付测试

若环境缺少 pytest，先安装（不改变仓库文件）：

```bash
python3 -m pip install "pytest>=8.0"
```

在 `icon-microinteraction/` 目录执行：

```bash
cd icon-microinteraction
python3 -m pytest scripts/test_delivery.py -q
```

测试只用 Python 标准库与 pytest；若 `PATH` 中有 Node 18+，会额外直接驱动
`solution/interactions.js` 状态机做行为断言（无 Node 时退化为静态契约断言，不 skip）。

定量测量脚本（可选，Node 18+）：

```bash
cd icon-microinteraction
node scripts/measure_interaction.js --json
```

## 4. 参数 / 配置载体与回滚

**没有散落的硬编码阈值**：JS 时间阈值全部来自 `solution/interactions.js` 的
`CONFIG` 对象；CSS 动效时长与缩放全部来自 `solution/styles.css` 的 `:root`
CSS 变量。修改后**刷新浏览器即生效，无需构建或重启**；回滚即恢复下表默认值
（或 `git checkout -- solution/interactions.js solution/styles.css`）。

| 配置项 | 载体 | 默认值 | 允许范围 | 回滚值 |
|---|---|---|---|---|
| `LONG_PRESS_MS` | `interactions.js` → `CONFIG` | `450` | 300–700 | `450` |
| `BOUNCE_MS` | `interactions.js` → `CONFIG` | `600` | 300–900 | `600` |
| `ERROR_MS` | `interactions.js` → `CONFIG` | `800` | 400–1500 | `800` |
| `CLICK_SCALE_MS` | `interactions.js` → `CONFIG` | `220` | 120–350 | `220` |
| `P95_THRESHOLD_MS` | `interactions.js` → `CONFIG` | `1200` | 500–2000 | `1200` |
| `MEDIAN_THRESHOLD_MS` | `interactions.js` → `CONFIG` | `600` | 450–900 | `600` |
| `--duration-hover` | `styles.css` → `:root` | `180ms` | 80–300ms | `180ms` |
| `--duration-click` | `styles.css` → `:root` | `220ms` | 120–350ms | `220ms` |
| `--duration-bounce` | `styles.css` → `:root` | `600ms` | 300–900ms | `600ms` |
| `--duration-shake` | `styles.css` → `:root` | `300ms` | 150–500ms | `300ms` |
| `--scale-active` | `styles.css` → `:root` | `0.90` | 0.85–0.96 | `0.90` |
| `--bounce-peak` | `styles.css` → `:root` | `1.12` | 1.05–1.20 | `1.12` |

## 5. 人工核对路径

1. 打开 <http://127.0.0.1:8000/solution/>，确认四张卡片与 `assets/reference.png` 排布一致。
2. 鼠标移入铃铛：卡片与图标变为 `#38bdf8`，`data-state="hover"`；移出回到 `idle`。
3. 按住爱心 < 450ms 后松开：`data-selected` 与 `aria-pressed` 翻转。
4. 按住评星 ≥ 450ms：进入 `longpress` 并回弹 600ms，选中复位；松开不触发点击。
5. 按住后 449ms 内移出卡片或按 Esc：状态回 `idle`，无回弹、无点击。
6. 键盘 Tab 聚焦后按 `Enter` / `Space` 切换，按 `Escape` 取消。
7. 开发者工具 Rendering → Emulate CSS media feature `prefers-reduced-motion: reduce`：
   `html[data-reduced-motion="true"]`，动画与过渡停止。
8. 控制台执行 `window.IconMicroApp.triggerError('heart')`：进入 `error` 抖动并播报，
   约 800ms 后恢复；`performance.getEntriesByType('mark')` 含 `icon-micro:error:heart`。

## 6. 文件结构

```text
solution/
├── index.html          # 页面结构、4 个图标按钮、内置 file:// 兜底 symbol
├── styles.css          # 视觉、动效、响应式、prefers-reduced-motion
├── interactions.js     # 状态机、事件绑定、FrameProbe、CONFIG
└── README.build.md     # 本文件
```
