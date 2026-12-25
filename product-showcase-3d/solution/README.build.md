# 参考成品构建与运行说明 · HALO 01（#03803）

## 1. 技术栈

| 项 | 说明 |
|---|---|
| 渲染 | Three.js **0.160.0**（本地 vendored，MIT；`vendor/three.module.min.js` + `vendor/addons/`） |
| 语言/模块 | 原生 ES Modules + importmap，无打包步骤（HTTP 路径）；`standalone.html` 为 esbuild 0.21.5 生成的单文件离线版 |
| 样式 | 原生 CSS（自定义属性 + 两档媒体查询 768px / 480px） |
| 后端/数据库 | 无 |
| 素材 | `assets/product-model.glb`（glTF 2.0）、`assets/texture-diffuse.png`、`assets/reference.png`，全部自建 CC0-1.0 |

## 2. 快速运行

```bash
cd product-showcase-3d
python3 -m http.server 8000 --bind 127.0.0.1
# 打开 http://127.0.0.1:8000/solution/index.html
```

- 替代：`npx serve -l 8000 product-showcase-3d`，或直接双击 `solution/index.html`（`file://` 自动跳 `solution/standalone.html`）。
- 浏览器要求：Chrome 115+ / Firefox 115+（WebGL 2、ES Modules）。
- 复现命令（在仓库根目录）：

```bash
python3 product-showcase-3d/scripts/check_deliverable.py
python3 product-showcase-3d/scripts/check_launch.py
python3 product-showcase-3d/scripts/build_assets.py --check
node --test product-showcase-3d/scripts/check_logic.mjs
```

## 3. 模块职责

| 文件 | 职责 |
|---|---|
| `index.html` | 页面骨架、importmap、画布/控制面板/加载态/错误面板/HUD DOM；`file://` 跳转 `standalone.html` |
| `styles.css` | 桌面双栏布局、768px 与 480px 断点、加载动画、错误面板默认 `display:none` 仅错误态显示、`prefers-reduced-motion` |
| `config.js` | `CONFIG` 唯一参数载体、`DEFAULTS_ROLLBACK` 回滚值、`resolveDefaults()`（URL 查询参数）、`resolveAssetUrl()`（standalone 覆盖） |
| `metrics.js` | 纯函数：`percentile`、`summarizeFrameTimes`、`computeErrorRate`、`evaluateMetrics`、`nextBreakpoint`、`formatMetrics` |
| `main.js` | 创建 WebGLRenderer / Scene / Camera / 灯光 / OrbitControls；加载 GLB 与贴图；材质与色温切换；键盘与重置视角；错误态；指标采集与 `window.__showcase` |
| `standalone.html` | 内联 JS/CSS/GLB/贴图的单文件版本（约 1.0 MB） |
| `vendor/` | Three.js r160 原样拷贝，许可证见 `vendor/LICENSE.three.txt` |

关键实现要点（对应需求）：

```js
// main.js · 错误态：WebGL 不可用 / 加载失败 / 超时 / 上下文丢失时进入统一错误状态
function showError(message, detail) {
  state.failed = true;
  state.errors += 1;
  stopLoop = true;
  document.body.dataset.state = 'error';
  els.errorPanel.classList.remove('is-hidden');
  els.errorMessage.textContent = message;
  window.dispatchEvent(new CustomEvent('showcase:error', { detail: { message, detail } }));
}

// main.js · 材质切换：替换 map、颜色、粗糙度、金属度，并从 CONFIG 取全部参数
for (const material of state.bodyMaterials) {
  material.map = state.texture;
  material.color.setHex(preset.color);
  material.roughness = preset.roughness;
  material.metalness = preset.metalness;
  material.needsUpdate = true;
}
```

## 4. 配置与回滚（参数载体）

所有可调参数都在 **`solution/config.js` 的 `CONFIG`**；修改后刷新页面即可生效，不需要重启服务、不需要重新构建（`standalone.html` 需重跑 `scripts/build_standalone.py` 重新内联）。`main.js` 不硬编码配色、资产路径、断点与阈值（`scripts/check_deliverable.py` 第 4 项逐项扫描）。

| 参数 | 位置 | 默认值（回滚值） | 生效方式 |
|---|---|---|---|
| 默认材质 | `CONFIG.defaults.material` | `matte`（哑光白） | 刷新；或 `?material=metal` 覆盖 |
| 默认色温 | `CONFIG.defaults.color` | `warm`（暖白 2700K） | 刷新；或 `?color=cool` 覆盖 |
| 自动旋转 | `CONFIG.interaction.autoRotate` | `false` | 刷新 |
| 最大像素比 | `CONFIG.renderer.maxPixelRatio` | `2` | 刷新 |
| 相机距离范围 | `CONFIG.camera.minDistance` / `maxDistance` | `2.2` / `6.2` | 刷新 |
| 响应式断点 | `CONFIG.breakpoints.compact` / `narrow` | `768` / `480`（px） | 刷新，且须与 `styles.css` 媒体查询一致 |
| 首屏耗时阈值 | `CONFIG.metrics.firstFrameMedianMsMax` | `2000`（ms） | 刷新；rubric Q1 同值 |
| 帧率阈值 | `CONFIG.metrics.fpsP95Min` | `30`（fps） | 刷新；rubric Q2 同值 |
| 错误率阈值 | `CONFIG.metrics.errorRateMax` | `0.05`（5%） | 刷新；rubric Q3 同值 |
| 加载超时 | `CONFIG.loading.timeoutMs` | `15000`（ms） | 刷新 |
| 定量采样口径 | `CONFIG.metrics.coldLoadSamples` / `fpsSampleSeconds` | `5` 次 / `60` 秒 | 刷新；rubric 同口径 |

回滚操作：把上表「默认值」列写回 `CONFIG` 对应字段（或删除实验性改动）；`DEFAULTS_ROLLBACK` 对象在代码中保留了核心默认值，可用 `node --test scripts/check_logic.mjs` 确认默认值未被改偏。

查询参数只覆盖 `defaults`，未知值被忽略并回落到默认值：

```text
http://127.0.0.1:8000/solution/index.html?material=metal&color=cool
```

## 5. 指标口径与实测方法

- **首屏渲染耗时**：模块启动（`performance.now()`）到模型加载完成后的第一帧渲染结束、`body[data-state="ready"]`；取 5 次冷加载（新无痕窗口、清缓存）中位数，要求 `< 2000 ms`。
- **帧率 P95**：60 秒前台运行期间 `requestAnimationFrame` 帧间隔升序 P95，`fpsP95 = 1000 / p95Ms`；要求 `> 30 fps`（即 P95 帧间隔 `< 33.33 ms`）。
- **错误率**：`errors / interactions`；错误含 `showError`、`window.error`、`unhandledrejection`；交互含材质/色温按钮、重置视角、键盘与 OrbitControls `start` 事件；0 交互且 0 错误记为 `0`；要求 `< 0.05`。
- 读取方式：页面 HUD `#hud` 实时显示；控制台执行 `window.__showcase.getMetrics()` 与 `window.__showcase.getState()`。
- 边界值：严格不等式，恰好等于阈值判不达标（`metrics.js::evaluateMetrics`）。

## 6. 错误态与无障碍

- WebGL 探测失败（`canvas.getContext('webgl2'|'webgl')` 为 `null`）、渲染器构造异常、GLB/贴图加载失败、加载超时（15 s）、`webglcontextlost` 均进入 `body[data-state="error"]`，显示 `#error-panel`（中文原因 + 细节 + 重新加载按钮），并停止渲染循环。
- 画布 `tabindex="0"`、中文 `aria-label`；所有按钮原生 `<button type="button">` 带 `aria-pressed`；`#status` 为 `role="status" aria-live="polite"`；错误面板 `role="alert"`；`prefers-reduced-motion: reduce` 关闭加载旋转动画、自动旋转，`main.js` 读取 `matchMedia` 后强制 `controls.autoRotate = false`。

## 7. 重建与离线单文件

```bash
# 重建素材（固定种子，输出逐字节一致）
python3 product-showcase-3d/scripts/build_assets.py

# 重新生成 solution/standalone.html（需要 Node.js 20+ 与 npx；esbuild@0.21.5 按需获取）
python3 product-showcase-3d/scripts/build_standalone.py
```

`standalone.html` 用 esbuild 把 `main.js`、`config.js`、`metrics.js`、Three.js、GLTFLoader、OrbitControls、GLB 与 PNG 内联进单个 HTML；`resolveAssetUrl()` 优先读取 `globalThis.__SHOWCASE_ASSET_OVERRIDES__`（打包入口设置为 data URI），因此无需服务器即可在 `file://` 下运行。

## 8. 已知限制

- 需要 WebGL 2（或可用的 WebGL 1 + ES Modules）；极旧浏览器会落在错误态。
- 无后端、无真实商品接口、无多语言；模型为虚构产品的程序化几何体。
- `file://` 下必须使用 `standalone.html`（`index.html` 会自动跳转）；`index.html` 本身依赖 ES Modules 与 `fetch`，无法在 `file://` 直接加载 GLB。
