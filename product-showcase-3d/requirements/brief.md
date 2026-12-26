# 原始需求 · KERN 01 手摇咖啡磨豆机 3D 产品展示页

> 题号：`#03800` ｜ 订单：`12811` ｜ 场景：产品展示 ｜ 题型：Visual Coding 3D 场景 ｜ 难度：中等
> 客户：Fieldnote Supply（虚构精品咖啡器具品牌）｜ 产品：KERN 01 手摇咖啡磨豆机（虚构）
> 说明：本需求为真实委托风格的脱敏虚构案例；两轮演进模拟客户在第一版上线反馈后的追加需求。

## 背景

Fieldnote Supply 准备把新品 **KERN 01 手摇咖啡磨豆机** 放到官网落地页，希望用**纯前端、可交互、可渲染的 3D 展示页**
替代静态产品图：访客打开页面即可 360° 查看产品、缩放观察细节、切换三种外观材质，并在桌面与手机上都获得可用的浏览体验。

客户提供的输入素材（随交付包提供，来源与授权见 `assets/LICENSE.assets.md`）：

- `assets/reference.png`：视觉参考图（产品造型、暖色棚拍背景、三种材质色板与规格标注：H 217 mm / D 116 mm）。
- `assets/model.glb`：KERN 01 模型（glTF 2.0 二进制），9 个命名节点：
  `Base`、`GripRing`、`Body`、`Collar`、`Hopper`、`Lid`、`Dial`、`CrankArm`、`CrankKnob`；
  3 个材质槽：`body`（底座/机身）、`accent`（握持圈/颈环/摇柄旋钮）、`metal`（豆仓/顶盖/摇柄/刻度旋钮）。
- `assets/textures/`：三张 256×256 可平铺漫反射贴图 —— `ceramic-mist.png`（晨雾白陶瓷）、
  `walnut-grain.png`（胡桃木纹）、`brushed-steel.png`（拉丝钢）。
- 页面文案：产品名 `KERN 01`、副标题 `手摇咖啡磨豆机`、题号 `#03800`。

## 第 1 轮：把产品 3D 展示做出来

客户第一版只要求“能看、能转、能换外观”，后续轮次不得破坏本轮行为：

- **R1.1 模型展示**：通过 `GLTFLoader` 加载本地 `assets/model.glb`，在暖色深色棚拍背景上居中展示；
  相机初始位置、目标点与缩放区间来自 `solution/config.js` 的 `camera` 段（初始方位 35°、俯仰 74°）。
- **R1.2 拖拽旋转**：在画布上按住拖动可环绕产品旋转（支持鼠标与单指触控）；
  指针水平位移按 `rotation.degreesPerPixel` 换算为方位角，垂直位移按 `rotation.polarDegreesPerPixel` 换算为俯仰角，
  俯仰角限制在 `camera.polarMinDeg`–`camera.polarMaxDeg` 之间。
  方位角**边界值**：`0°` 与 `359°` 都在合法区间内，越过 359° 后回绕到 0° 附近（例如 359° + 2° → 1°），不得出现负角或 ≥360°。
- **R1.3 滚轮/双指缩放**：滚轮、双指捏合与 `+` / `-` 键可缩放；缩放倍率限幅 **0.5–2.0**，
  默认 1.0；相机距离与缩放倍率互逆（`baseDistance / zoom`），始终落在 `camera.minDistance`–`camera.maxDistance`。
- **R1.4 三种材质切换**：提供「晨雾白（ceramic）」「胡桃木（walnut）」「拉丝钢（steel）」三个按钮；
  切换时替换 `body` / `accent` / `metal` 三个材质槽的贴图、颜色、粗糙度与金属度；
  当前按钮 `aria-pressed="true"`，状态文本同步；默认材质为「晨雾白」。
- **R1.5 交互提示与状态**：页面显示产品名、题号、操作提示（拖拽旋转 / 滚轮缩放 / 方向键旋转）；
  状态栏实时显示材质、研磨档位、自动旋转与布局。
- **R1.6 纯前端与离线可用**：不引入后端接口、数据库或真实商品数据；Three.js 通过 `solution/vendor/` 本地引入
  （`three 0.160.0` + `GLTFLoader` + `BufferGeometryUtils`），不依赖 CDN；任意静态文件服务器可启动。
- **R1.7 错误兜底**：WebGL 不可用或模型加载失败时，在页面显示明确中文错误提示（如「加载失败：…」），
  不得白屏或抛出未捕获异常。

## 第 2 轮演进：材质细节、研磨档位、响应式、无障碍与定量口径

客户在第一版上线评审后追加以下要求（不得破坏第 1 轮行为）：

- **R2.1 研磨档位旋钮**：提供 1–24 档的研磨档位滑块（默认 12 档）；
  档位变化时，模型正面 `Dial` 节点按 `grind.dialDegreesPerStep`（9°/档）旋转，档位文本与 `aria-valuetext` 同步。
- **R2.2 自动旋转与重置视角**：提供「自动旋转」开关按钮（`aria-pressed` 同步，默认开）与「重置视角」按钮；
  自动旋转默认 18°/秒并随 `prefers-reduced-motion: reduce` 禁用；重置视角回到初始方位 35°、俯仰 74°、缩放 1.0。
- **R2.3 材质加载失败回退**：贴图加载失败时捕获异常并自动回退到默认材质「晨雾白」，
  状态栏与 `state().textureFallback` 记录 `from → to`；若默认材质贴图也失败，则使用纯色材质渲染并给出提示。
- **R2.4 响应式布局**：视口宽度 ≤ **720** px 时命中紧凑布局 —— `body.is-compact`、`body.dataset.layout === 'compact'`，
  控件重排为单列 / 底部横排且无横向滚动条；断点值只在 `solution/config.js` 的 `responsive.compactBreakpointPx` 配置，
  CSS 不硬编码断点。
- **R2.5 无障碍**：画布可聚焦（`tabindex="0"`，`role="img"` + 中文 `aria-label`）；所有按钮可 Tab 聚焦且有
  `:focus-visible` 2px 描边；状态文本为 `aria-live="polite"`；键盘操作：`1/2/3` 切材质、方向键旋转、`+/-` 缩放、
  `A` 自动旋转、`R` 重置视角（焦点在滑块/输入框时不拦截按键）。
- **R2.6 可调参数单源**：相机、缩放、旋转、材质、研磨、响应式、性能阈值全部集中在 `solution/config.js`；
  `main.js` 与 `logic.js` 不写业务数字字面量；同时支持 URL 查询参数覆盖
  （`?autorotate=0&material=walnut&grind=18&zoom=1.4`），改配置刷新即生效，无需构建。
- **R2.7 定量口径**：页面暴露 `window.__showcase.state()` 与 `window.__showcase.snapshot()`；
  - 旋转响应延迟：拖拽指针事件到下一渲染帧的 Δms，取最近 **5** 次拖拽的**中位数**；
  - 帧间隔 P95：取最近 **120** 帧 `requestAnimationFrame` 帧间隔，升序取第 **95** 位；
  - 错误率：异常帧（帧间隔 > **250** ms、负值或 NaN）/ 总帧数；同时统计控制台未捕获异常数；
  - **10 秒内**可手动完成「旋转、缩放、材质切换」三项操作视为操作通过；交互指标取 **3 次**独立加载运行的**中位数**。
- **R2.8 参考图与视觉一致性**：页面配色、产品比例、三种材质色板与 `assets/reference.png` 保持一致；
  深色暖调背景、产品居中、落地柔和阴影。

## 交付边界（不做什么）

- 不做后端服务、数据库、登录、支付或购物车；不接真实商品 API。
- 不做视频导出、多语言国际化、AR、VR。
- 不使用真实品牌、商标、摄影图或未授权第三方素材。
