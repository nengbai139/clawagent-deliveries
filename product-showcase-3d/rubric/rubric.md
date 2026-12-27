# 验收 Rubric · KERN 01 手摇咖啡磨豆机 3D 产品展示（#03800）

**判定规则**：视觉（V）、功能（F）、定量（Q）三类共 14 条，每条只能判「是」或「否」。
全部为「是」⇒ 本题通过；任一条为「否」⇒ 不通过（记录编号与复核输出）。
定量阈值与 `solution/config.js` 单一来源一致，自动复核入口：浏览器控制台执行
`window.__showcase.snapshot()`，查看 `meets.rotateLatency` / `meets.frameP95` / `meets.errorRate` /
`meets.consoleErrors` / `meets.all`。

## 0. 口径定义（与 `solution/config.js` 的 `performance` 段一致）

- **交互帧率 / 延迟口径**：性能与操作指标取 **3 次**独立加载运行的**中位数**作为最终判定值。
- **旋转响应延迟**：拖拽指针事件到下一渲染帧的 Δms，取最近 **5** 次拖拽的**中位数**（`median([...])`）。
- **帧间隔 P95**：取最近 **120** 帧 `requestAnimationFrame` 帧间隔，升序排列后取第 **95** 位。
- **错误率**：`异常帧数 / 总帧数`；帧间隔 `> 250 ms`、负值或 `NaN` 记为异常帧；
  同时统计控制台未捕获异常数（`consoleErrors`），**控制台异常必须为 0**。
- **操作通过口径**：每次加载后 **10 秒内**可手动完成「旋转、缩放、材质切换」三项操作视为通过。

## 1. 视觉维度（Visual）

| 维度 | 编号 | 达标条件（判「是」的条件） | 判定方式（可复核） | 达成（是/否） |
|---|---|---|---|---|
| 视觉 | V1 | 页面加载完成后画布中央可见完整 KERN 01 主体（不是空白、不是全黑） | 打开 `solution/index.html` 截图；`window.__showcase.state().loaded === true` 且画布中心区域非背景像素占比 > 10% | □ 是　□ 否 |
| 视觉 | V2 | 三种材质（晨雾白 / 胡桃木 / 拉丝钢）外观可区分：主体贴图纹理与点缀色明显不同 | 依次点击三个材质按钮截图；`state().materialId` 依次为 `ceramic` / `walnut` / `steel`，且 `assets/textures/` 三张贴图哈希互不相同 | □ 是　□ 否 |
| 视觉 | V3 | 研磨档位滑块 1→24 时，模型正面刻度旋钮可见旋转且档位文本同步 | 拖动滑块后 `snapshot().state.grindSetting === 24`、`dialRotationDeg === 207`、`#grind-value` 显示 `24 / 24`，模型正面旋钮缺口位置变化 | □ 是　□ 否 |
| 视觉 | V4 | 紧凑布局（视口 ≤ 720 px）下控件单列重排、无横向滚动条 | 浏览器宽度设为 720 px 及以下：`document.body.dataset.layout === 'compact'`、`body.is-compact` 存在、`document.documentElement.scrollWidth <= window.innerWidth` | □ 是　□ 否 |
| 视觉 | V5 | 暖色深色棚拍背景、产品居中、带落地柔和阴影，构图与配色可与 `assets/reference.png` 对照 | 与 `assets/reference.png` 并排对照截图；`state().cameraDistance` 在 `minDistance`(2.6) 与 `maxDistance`(10.4) 之间 | □ 是　□ 否 |

## 2. 功能维度（Functional）

| 维度 | 编号 | 达标条件（判「是」的条件） | 判定方式（可复核） | 达成（是/否） |
|---|---|---|---|---|
| 功能 | F1 | 拖拽画布可 360° 环绕旋转产品；0° 与 359° 均可回绕 | 鼠标左键拖拽后 `state().azimuthDeg` 变化；控制台调用 `__showcase.rotateProduct(800, 0)` 后 `targetAzimuthDeg` 仍落在 [0, 360)；`logic.js` 单测覆盖 359°+2°→1° | □ 是　□ 否 |
| 功能 | F2 | 滚轮 / 双指 / `+` `-` 可缩放，倍率被限制在 0.5–2.0 | 滚轮缩放后 `state().zoom` 变化且始终 ∈ [0.5, 2.0]；`cameraDistance` ∈ [2.6, 10.4]；`__showcase.zoomProduct(5)` 返回 2.0、`zoomProduct(-10)` 返回 0.5 | □ 是　□ 否 |
| 功能 | F3 | 点击材质按钮切换 `body`/`accent`/`metal` 贴图与颜色，选中态与状态文本同步；贴图失败回退默认材质 | 点击按钮后 `aria-pressed="true"` 落在当前按钮；`#status-text` 含对应材质名；`state().materialId` 更新；失败路径见 `state().textureFallback` 与 `logic.js::materialAfterTextureError` | □ 是　□ 否 |
| 功能 | F4 | 自动旋转开关（按钮 / `A` 键）与重置视角（按钮 / `R` 键）生效；减少动态偏好命中时禁用自动旋转 | 点击后 `state().autoRotate` 翻转、`#auto-rotate-toggle` 的 `aria-pressed` 同步；`state().effectiveAutoRotate` 在 `prefers-reduced-motion: reduce` 下为 `false`；`resetView()` 后 `targetAzimuthDeg=35`、`targetPolarDeg=74`、`zoomTarget=1.0`，缓动收敛后 `azimuthDeg=35`、`polarDeg=74`、`zoom=1.0` | □ 是　□ 否 |
| 功能 | F5 | 键盘 `1/2/3` 切换材质、方向键旋转、`+/-` 缩放；按钮与画布 `:focus-visible` 可见 2px 焦点描边 | 按键后 `state().materialId` 依次切换；Tab 聚焦按钮可见 2px 描边；焦点在滑块上时方向键不被拦截 | □ 是　□ 否 |
| 功能 | F6 | 研磨档位滑块改变 `state().grindSetting`、`aria-valuetext` 与旋钮角度；WebGL / 模型失败有中文错误提示不白屏 | 拖动滑块后 `state().grindSetting` 与 `#grind-value` 同步；无 WebGL 时 `#loading` / `#status-text` 显示「加载失败：WebGL 不可用…」，`state().failed === true` 且页面不抛未捕获异常 | □ 是　□ 否 |

## 3. 定量维度（Quantitative）

口径（与 `solution/config.js` 的 `performance` 段一致）：旋转延迟取最近 **5** 次拖拽的**中位数**；
帧间隔 P95 取最近 **120** 帧升序第 **95** 位；错误率 = 异常帧数 / 总帧数（帧间隔 > 250 ms 记异常），
控制台异常数必须为 0；三项交互 **10 秒内**可手动完成；整体指标取 **3 次**独立加载运行的**中位数**。

| 维度 | 编号 | 达标条件（判「是」的条件） | 判定方式（可复核） | 达成（是/否） |
|---|---|---|---|---|
| 定量 | Q1 | 旋转延迟中位数 ≤ 50 ms | 完成 5 次拖拽后读 `snapshot().medianDragLatencyMs`，与 `budgets.rotateLatencyMedianMs`（50）比较；`meets.rotateLatency === true` | □ 是　□ 否 |
| 定量 | Q2 | 帧间隔 P95（最近 120 帧升序第 95 位）≤ 33.4 ms（约 30 fps 下限） | 页面稳定运行 ≥ 120 帧后读 `snapshot().p95FrameMs`，与 `budgets.frameP95Ms`（33.4）比较；`meets.frameP95 === true` | □ 是　□ 否 |
| 定量 | Q3 | 错误率 ≤ 1%（预算 0.01）且控制台异常数为 0 | 读 `snapshot().errorRate` 与 `snapshot().consoleErrors`；`meets.errorRate === true` 且 `meets.consoleErrors === true`、`consoleErrors === 0` | □ 是　□ 否 |

## 4. 自动复核片段

```js
// 1) 交互后拉取一次完整快照
const s = window.__showcase.snapshot();
console.table({
  rotateMedianMs: s.medianDragLatencyMs,
  frameP95Ms: s.p95FrameMs,
  errorRate: s.errorRate,
  consoleErrors: s.consoleErrors,
  rotateOk: s.meets.rotateLatency,
  p95Ok: s.meets.frameP95,
  errorOk: s.meets.errorRate,
  consoleOk: s.meets.consoleErrors,
  allOk: s.meets.all,
  materialId: s.state.materialId,
  grindSetting: s.state.grindSetting,
  dialRotationDeg: s.state.dialRotationDeg,
  zoom: s.state.zoom,
  azimuthDeg: s.state.azimuthDeg,
  layout: s.state.layout,
});
```

## 5. 复核结论

| 维度 | 通过条数 / 总条数 | 结论（是/否） |
|---|---|---|
| 视觉 V1–V5 | ＿＿ / 5 | □ 是　□ 否 |
| 功能 F1–F6 | ＿＿ / 6 | □ 是　□ 否 |
| 定量 Q1–Q3 | ＿＿ / 3 | □ 是　□ 否 |
| **总评** | **＿＿ / 14** | **□ 是　□ 否** |
