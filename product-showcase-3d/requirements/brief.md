# 原始需求 · HALO 01 桌面氛围灯 3D 产品展示页

> 题号：`#03803` ｜ 订单：`12814` ｜ 场景：产品展示 ｜ 题型：Visual Coding 3D 场景 ｜ 难度：中等
> 客户：Lumen Atelier（虚构家居品牌）｜ 产品：HALO 01 桌面氛围灯（虚构）
> 说明：本需求为真实委托风格的脱敏虚构案例，两轮演进模拟客户在第一版上线反馈后的追加需求。

## 背景

Lumen Atelier 准备把新品 **HALO 01 桌面氛围灯** 放到官网落地页，希望用一个**纯前端、可交互、可渲染的 3D 展示页**替代静态产品图：
访客打开页面即可 360° 查看灯具、切换外观材质与灯光色温，并在手机与桌面端都获得可用的浏览体验。

客户提供以下输入素材（均随交付包提供，来源见 `assets/LICENSE.assets.md`）：

- `assets/reference.png`：视觉参考图（产品造型、配色与三种材质/三种色温色卡）。
- `assets/product-model.glb`：HALO 01 模型，glTF 2.0 二进制；节点含 Base、BaseTrim、Switch、Stem、Joint、Arm、ArmJoint、Shade、Bulb；材质槽 `body`（底座/灯罩）、`accent`（灯杆/灯臂/开关）、`bulb`（灯泡）。
- `assets/texture-diffuse.png`：可平铺中性微颗粒漫反射贴图，用于三种材质的基础贴图。
- 页面文案：产品名 `HALO 01`、副标题 `桌面氛围灯`、题号 `#03803`。

## 第 1 轮：把产品 3D 展示做出来

客户第一版只要求“能看、能转、能换外观”，范围如下（后续轮次不得破坏本轮行为）：

- **R1.1 模型展示**：通过 `GLTFLoader` 加载 `assets/product-model.glb`，在深色舞台背景上居中展示；相机初始位置与目标点来自 `solution/config.js` 的 `CONFIG.camera`。
- **R1.2 拖拽旋转与缩放**：使用 `OrbitControls` 支持鼠标/触控拖拽环绕旋转（带阻尼）与滚轮/双指缩放；关闭平移；相机距离限制在 `CONFIG.camera.minDistance` 与 `maxDistance` 之间（默认 2.2–6.2）。
- **R1.3 三种材质切换**：提供「哑光白（matte）」「阳极银（metal）」「胡桃木（walnut）」三个按钮；切换时更新 `body` 与 `accent` 材质的颜色、粗糙度、金属度与贴图重复次数；灯泡材质保持发光。当前按钮 `aria-pressed="true"`，状态文本同步。
- **R1.4 加载态**：模型与贴图加载期间显示可见的加载遮罩与进度文案（如 `正在加载 3D 模型… 1/2`），首帧渲染完成后隐藏；不得出现空白页面无反馈。
- **R1.5 本地自包含**：不接入任何外部 CDN、不依赖后端服务、不引入构建步骤；Three.js 及 addons 放 `solution/vendor/`，页面由任意静态服务器即可启动（默认 `python3 -m http.server 8000`）。
- **R1.6 基础兜底**：WebGL 创建失败或模型/贴图加载失败时，必须显示明确中文错误提示与「重新加载」按钮，不得白屏或抛出未捕获异常。

## 第 2 轮演进：色温、响应式、无障碍与可量化验收

第一版验收后，客户追加如下需求（在保留第 1 轮全部行为的前提下）：

- **R2.1 色温切换**：新增「暖白 2700K（warm）」「中性 4000K（neutral）」「冷白 6500K（cool）」三个按钮；切换时同步更新灯泡材质的自发光颜色与强度、灯口点光源颜色与强度、环境光色调以及页面 `--glow-color` CSS 变量；当前按钮 `aria-pressed="true"`。
- **R2.2 响应式布局**：在 `max-width: 768px` 与 `max-width: 480px` 两档断点下，控制面板从右侧栏变为底部抽屉并收紧间距；页面不出现横向滚动、按钮不重叠且保持可点击；JS 通过 `CONFIG.breakpoints` 同步 `document.body.dataset.layout`（`wide` / `compact` / `narrow`）。
- **R2.3 错误态加固**：除 R1.6 外，加载超过 `CONFIG.loading.timeoutMs`（默认 15000 ms）判为超时并进入错误态；运行中 `webglcontextlost` 同样进入错误态并停止渲染循环；错误面板显示中文原因与细节，可重新加载。
- **R2.4 配置集中与可回滚**：全部可调参数（资产路径、相机、光照、材质与色温预设、断点、性能阈值、超时）集中在 `solution/config.js` 的 `CONFIG`；页面逻辑不得重复硬编码这些数值。支持 `?material=<id>&color=<id>` 覆盖默认选中项，未知值回落到默认值；默认值与回滚值见 `solution/README.build.md`。
- **R2.5 无障碍**：画布 `tabindex="0"` 且带中文 `aria-label`；所有控制项为原生 `<button type="button">` 并带 `aria-pressed`；状态区 `role="status" aria-live="polite"`；错误面板 `role="alert"`；键盘支持 ←/→ 旋转、↑/↓ 缩放、R 重置；`prefers-reduced-motion: reduce` 时关闭加载旋转动画与自动旋转。
- **R2.6 性能指标可观测**：页面 HUD 展示首屏耗时、FPS P95、错误率与采样帧数；`window.__showcase.getMetrics()` 返回 `firstFrameMs`、`p95FrameMs`、`fpsP95`、`errorRate` 及阈值判定结果；`window.__showcase.getState()` 返回模型节点、交互绑定、当前材质/色温等可自动化核验状态。
- **R2.7 定量验收口径**：首屏渲染耗时取 5 次冷加载的中位数，要求 < 2000 ms；帧率取 60 秒运行期 `requestAnimationFrame` 帧间隔升序 P95，要求 > 30 fps；错误率 = 错误数 / 交互操作总数，要求 < 5%；边界值取严格不等式（恰好等于阈值判不达标）。
- **R2.8 离线降级路径**：直接双击 `solution/index.html`（`file://` 协议）时自动跳转到单文件离线版 `solution/standalone.html`；该文件内联 Three.js、模型、贴图与样式，无外部请求即可交互。

## 不做什么（范围边界）

- 不做后端服务、数据库、账号体系、真实支付或真实商品接口。
- 不接入外部 CDN、不下载付费素材、不使用真实生产数据、个人隐私或有效凭证。
- 不产出视频、原生移动端安装包，不要求服务端渲染（SSR）。
- 不做多语言切换与真实商品 SKU/价格逻辑。

## 交付物与验收

交付目录为 `product-showcase-3d/`，包含四部分：`requirements/brief.md`（本文件）、`assets/`（输入素材与授权表）、`solution/`（可运行参考成品与构建说明）、`rubric/rubric.md`（视觉/功能/定量三维度二值 rubric）。
验收按 `rubric/rubric.md` 18 条逐项判定；自检命令：`python3 scripts/check_deliverable.py`（输出 `4 passed`）与 `python3 scripts/check_launch.py`（输出 `launch ok`）。
