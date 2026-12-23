# 参考成品构建与启动说明 · Prism Orbit 加载动画

- 订单：11620 / 题号 #02609
- 技术栈：原生 HTML5 + CSS3 + ES2020 JavaScript + 内联 SVG，**无构建步骤、无 npm 依赖、无外部网络请求**。
- 浏览器要求：Chrome 115+ 或 Firefox 115+。

## 1. 干净环境前置检查

只需要当前仓库的 `loading-animation/solution/` 目录，无需安装第三方包、无需环境变量、无需数据库：

```bash
python3 --version                      # 参考验证环境 Python 3.12.3
ls loading-animation/solution          # 应看到 index.html styles.css animation.js README.build.md
```

## 2. 三种启动路径（任选其一）

### 路径 A：Python 静态服务器（推荐，端口 8000）

```bash
cd loading-animation
python3 -m http.server 8000 --directory solution
```

浏览器打开 <http://127.0.0.1:8000/>。停止用 `Ctrl+C`。

### 路径 B：Node 静态服务器（无 Python 时）

```bash
npx serve loading-animation/solution -l 8000
```

浏览器打开 <http://127.0.0.1:8000/>。

### 路径 C：直接打开文件

直接双击或拖入浏览器 `loading-animation/solution/index.html`（`file://` 协议可运行；`animation.js` 为普通脚本，不依赖模块跨域）。

## 3. 验收观察点

1. 打开页面即自动加载：`#progress-percent` 从 `0%` 走到 `100%`，约 3.2 秒后 `#status-text` 显示「加载完成」，`#loading-overlay` 的 `data-state` 变为 `complete`。
2. 加载超过 2 秒时，状态文案切换为「仍在加载，请稍候…」。
3. 点击 `#replay-btn`：进度归零并重新播放。
4. 点击 `#toggle-motion-btn`：按钮 `aria-pressed`、`html[data-reduced-motion]` 与 `body[data-reduced-motion]` 同步切换；开启后动画停止并保持静态圆弧。
5. 系统开启「减少动态效果」后刷新页面：`prefers-reduced-motion: reduce` 命中，初始即 `aria-pressed="true"`、动画时长 0。
6. 打开 DevTools 设备模式 375×667：SVG 等比缩放，无横向滚动，圆弧不被裁剪。
7. 性能指标面板：`#metric-loop`（3 次循环时长中位数）、`#metric-p95`（100 次 rAF 间隔 P95）、`#metric-error`（异常帧率）。

## 4. 参数 / 配置载体与回滚

参数没有散落在代码中，集中放在两个载体：

| 载体 | 参数 | 默认值（回滚值） | 修改后如何生效 |
|---|---|---|---|
| `solution/styles.css` `:root` | `--spin-duration` | `900ms` | 修改后刷新页面即可，无需构建/重启 |
| `solution/styles.css` `:root` | `--segment-duration` | `1500ms` | 同上 |
| `solution/styles.css` `:root` | `--spinner-size` | `240px` | 同上 |
| `solution/styles.css` `:root` | `--bar-width` | `280px` | 同上 |
| `solution/animation.js` `DEFAULT_CONFIG` | `durationMs` | `3200` | 修改默认值或调用 `LoadingDemo.configure({ durationMs: 1600 })` |
| `solution/animation.js` `DEFAULT_CONFIG` | `statusDelayMs` | `2000` | 同上 |
| `solution/animation.js` `DEFAULT_CONFIG` | `frameSamples` | `100` | 同上 |
| `solution/animation.js` `DEFAULT_CONFIG` | `frameThresholdMs` | `50` | 同上 |
| `solution/animation.js` `DEFAULT_CONFIG` | `loopCycles` | `3` | 同上 |

URL 查询参数覆盖示例（刷新即生效，无需重启）：

```text
http://127.0.0.1:8000/?duration=1600&statusDelay=900&samples=120&threshold=60&loopCycles=3
```

**回滚**：删除 URL 查询参数，或将上述 CSS 变量 / `DEFAULT_CONFIG` 恢复为表中默认值即可回到基准行为。
