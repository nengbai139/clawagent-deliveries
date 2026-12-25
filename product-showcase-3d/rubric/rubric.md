# 验收 Rubric · AURA Mini 3D 产品展示（#03797）

**判定规则**：视觉（V）、功能（F）、定量（Q）三类共 14 条，每条只能判「是」或「否」。
全部为「是」⇒ 本题通过；任一条为「否」⇒ 不通过（记录编号与复核输出）。
定量阈值与 `solution/config.js` 单一来源一致，自动复核入口：浏览器控制台执行
`window.__showcase.snapshot()`，查看 `meets.rotateLatency` / `meets.frameP95` / `meets.errorRate` / `meets.all`。

## 1. 视觉维度（Visual）

| 维度 | 编号 | 达标条件（判「是」的条件） | 判定方式（可复核） | 达成（是/否） |
|---|---|---|---|---|
| 视觉 | V1 | 页面加载完成后画布中央可见完整产品主体（不是空白、不是全黑） | 打开 `solution/index.html` 截图；`window.__showcase.state().loaded === true` 且画布中心区域非背景像素占比 > 10% | □ 是　□ 否 |
| 视觉 | V2 | 三种材质（陶瓷白 / 拉丝铝 / 水磨石）外观可区分：主体贴图纹理与点缀色明显不同 | 依次点击三个材质按钮截图；`state().materialId` 依次为 `ceramic` / `metal` / `terrazzo`，且三张 `textures/*.png` 哈希互不相同 | □ 是　□ 否 |
| 视觉 | V3 | 关闭主光后画面明显变暗但产品仍可见；重新打开恢复 | 点击「主光」按钮前后各截图一张；`state().keyLightVisible` 由 `true` 变 `false` 再变 `true` | □ 是　□ 否 |
| 视觉 | V4 | 深色背景、产品居中、带落地阴影，参考图 `assets/reference.png` 的构图与配色可对照 | 与 `assets/reference.png` 并排对照；`state().cameraDistance` 在 `minDistance`(2.2) 与 `maxDistance`(6.5) 之间 | □ 是　□ 否 |
| 视觉 | V5 | 紧凑布局下控件栏纵向重排、按钮全宽、无横向滚动条 | 浏览器宽度设为 768px 及以下：`document.body.dataset.layout === 'compact'`，`document.documentElement.scrollWidth <= window.innerWidth` | □ 是　□ 否 |

## 2. 功能维度（Functional）

| 维度 | 编号 | 达标条件（判「是」的条件） | 判定方式（可复核） | 达成（是/否） |
|---|---|---|---|---|
| 功能 | F1 | 拖拽画布可环绕旋转产品 | 鼠标左键拖拽后 `snapshot().state.azimuthRad` 或 `polarRad` 发生变化 | □ 是　□ 否 |
| 功能 | F2 | 滚轮可缩放且距离被限制在配置区间内 | 滚轮缩放后 `state().cameraDistance` 变化且始终 ∈ [2.2, 6.5] | □ 是　□ 否 |
| 功能 | F3 | 点击材质按钮切换 `body` 贴图/颜色与 `accent` 点缀色，选中态与状态文本同步 | 点击按钮后：`aria-pressed="true"` 落在当前按钮；`#status-text` 含对应材质名；`state().materialId` 更新 | □ 是　□ 否 |
| 功能 | F4 | 光照按钮 / 快捷键 `L` 切换主平行光可见性，按钮状态与文本同步 | 点击后 `state().keyLightVisible === false`、`#light-toggle` 的 `aria-pressed="false"`、文本含「主光：关」 | □ 是　□ 否 |
| 功能 | F5 | 键盘 `1/2/3` 切换材质、`R` 复位视角；按钮 `:focus-visible` 焦点态可见 | 按键后 `state().materialId` 依次切换；按 R 后 `azimuthRad` 回到初始值；Tab 聚焦按钮可见 2px 焦点描边 | □ 是　□ 否 |
| 功能 | F6 | 减少动态偏好命中时禁用自动旋转；WebGL / 模型失败有中文错误提示不白屏 | DevTools 模拟 `prefers-reduced-motion: reduce`：`state().reducedMotion === true` 且 `state().autoRotate === false`；断网/坏路径时 `#loading` 显示「加载失败：…」 | □ 是　□ 否 |

## 3. 定量维度（Quantitative）

口径（与 `solution/config.js` 的 `performance` 段一致）：
- **旋转响应延迟**：拖拽指针事件到下一渲染帧的 `Δms`，取最近 **5** 次拖拽的**中位数**（`median([...])`）；
- **帧间隔 P95**：取最近 **100** 帧 `requestAnimationFrame` 帧间隔，升序排列后取**第 95 位**；
- **错误率**：`异常帧 / 总帧`；帧间隔 `> 250 ms`、负值或 `NaN` 记为异常帧。

| 维度 | 编号 | 达标条件（判「是」的条件） | 判定方式（可复核） | 达成（是/否） |
|---|---|---|---|---|
| 定量 | Q1 | 旋转延迟中位数 ≤ 50 ms | 完成 5 次拖拽后读 `snapshot().medianDragLatencyMs`，与 `budgets.rotateLatencyMedianMs`（50）比较；`meets.rotateLatency === true` | □ 是　□ 否 |
| 定量 | Q2 | 帧间隔 P95（最近 100 帧升序第 95 位）≤ 33.4 ms（约 30 fps 下限） | 页面稳定运行 ≥ 100 帧后读 `snapshot().p95FrameMs`，与 `budgets.frameP95Ms`（33.4）比较；`meets.frameP95 === true` | □ 是　□ 否 |
| 定量 | Q3 | 错误率 ≤ 1% | 读 `snapshot().errorRate`（`abnormalFrames / totalFrames`），与 `budgets.errorRate`（0.01）比较；`meets.errorRate === true` | □ 是　□ 否 |

## 4. 自动复核片段

```js
// 1) 交互后拉取一次完整快照
const s = window.__showcase.snapshot();
console.table({
  rotateMedianMs: s.medianDragLatencyMs,
  frameP95Ms: s.p95FrameMs,
  errorRate: s.errorRate,
  rotateOk: s.meets.rotateLatency,
  p95Ok: s.meets.frameP95,
  errorOk: s.meets.errorRate,
  allOk: s.meets.all,
  materialId: s.state.materialId,
  lightOn: s.state.lightOn,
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
