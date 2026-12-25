# 验收 Rubric · HALO 01 桌面氛围灯 3D 产品展示（#03803）

- 题号：`#03803` ｜ 订单：`12814` ｜ 场景：产品展示 ｜ 题型：Visual Coding 3D 场景 ｜ 难度：中等
- 适用对象：本交付包内的参考成品 `solution/index.html`（或受测者按 `requirements/brief.md` 提交的作品）。
- 判定方式：全部条目为二值判定（是 / 否）；「是否达标」列填「是」当且仅当达标条件成立。
- 总通过条件：视觉、功能、定量三个维度**全部条目均为「是」**；任一条为「否」即整体不通过。
- 运行环境：Chrome 115+ 或 Firefox 115+；本地静态服务器 `python3 -m http.server 8000`（或 `npx serve -l 8000`、单文件 `solution/standalone.html`）。
- 定量口径：首屏渲染耗时取 **5 次冷加载**（新开无痕窗口、禁用缓存）的中位数；帧率取 **60 秒**运行期 `requestAnimationFrame` 帧间隔升序 **P95** 换算 FPS；错误率 = 控制台错误与未捕获异常数 / 交互操作总数；边界值统一取严格不等式（恰好等于阈值判「否」）。
- 阈值来源：`solution/config.js` 的 `CONFIG.metrics`（`firstFrameMedianMsMax=2000`、`fpsP95Min=30`、`errorRateMax=0.05`）；页面实测值显示在 `#hud` 并可通过 `window.__showcase.getMetrics()` 读取。

## 视觉维度

| 维度 | 编号 | 达标条件 | 判定方式 | 是否达标 |
|---|---|---|---|---|
| 视觉 | V1 | 1280×800 视口首屏可见完整 HALO 01 台灯模型（底座、灯杆、灯臂、灯罩、灯泡均可见），画布无空白、黑屏或模型裁切 | 打开 `solution/index.html`，等待 `body[data-state="ready"]` 后截图，与 `assets/reference.png` 并排核对；模型主体占视口面积 20%–70% | 是 / 否 |
| 视觉 | V2 | 三种材质切换后主体颜色与质感明显区分：哑光白低反光暖白、阳极银高金属反光、胡桃木暖棕纹理 | 依次点击三个 `[data-material]` 按钮并截图，核对 `body[data-material]`；三张截图主体区域平均色两两 RGB 欧氏距离均大于 25 | 是 / 否 |
| 视觉 | V3 | 三种色温切换后灯泡发光色与受光色调可区分：2700K 暖橙、4000K 中性暖白、6500K 冷白，且不改变材质贴图 | 依次点击三个 `[data-color]` 按钮，核对 `--glow-color` CSS 变量、按钮 `aria-pressed` 与截图；切换前后材质区域截图一致 | 是 / 否 |
| 视觉 | V4 | 768px 与 480px 两档断点下布局不重叠、无横向滚动、按钮完整可点；加载态有可见进度文案而非空白 | DevTools 设为 768×900 与 480×844，核对 `document.body.dataset.layout` 分别为 `compact` 与 `narrow`、`document.documentElement.scrollWidth <= innerWidth`；首次加载时 `#loading` 可见且文本非空 | 是 / 否 |
| 视觉 | V5 | 错误态可见且给出中文原因与重试入口（WebGL 不可用或资产加载失败），页面不白屏 | 控制台覆盖 `HTMLCanvasElement.prototype.getContext` 返回 `null` 后刷新，核对 `body[data-state="error"]`、`#error-panel` 可见且 `#error-message` 非空 | 是 / 否 |

## 功能维度

| 维度 | 编号 | 达标条件 | 判定方式 | 是否达标 |
|---|---|---|---|---|
| 功能 | F1 | 本地静态服务器可加载 `assets/product-model.glb` 与 `assets/texture-diffuse.png`，模型节点 Base、BaseTrim、Switch、Stem、Joint、Arm、ArmJoint、Shade、Bulb 全部存在 | 运行 `python3 scripts/check_launch.py` 应输出 `launch ok`；或核对 `window.__showcase.getState().modelNodes` 包含全部节点名 | 是 / 否 |
| 功能 | F2 | 拖拽画布可环绕旋转模型，滚轮/双指可缩放，相机距离限制在 2.2–6.2 之间，平移被禁用 | 拖拽与滚轮后核对截图/相机位置变化；缩放到极限时读取相机到 target 距离 ∈ [2.2, 6.2]；右键拖拽不移动 target | 是 / 否 |
| 功能 | F3 | 三种材质按钮可切换，点击后 `aria-pressed` 仅当前项为 `true`，状态文本同步显示材质中文名 | 依次点击三个 `[data-material]` 按钮，核对 `[aria-pressed="true"]` 唯一且 `#status` 含对应标签（哑光白 / 阳极银 / 胡桃木），`body[data-material]` 一致 | 是 / 否 |
| 功能 | F4 | 三种色温按钮可切换，点击后 `aria-pressed` 仅当前项为 `true`，状态文本同步显示色温标签与 K 值 | 依次点击三个 `[data-color]` 按钮，核对 `[aria-pressed="true"]` 唯一且 `#status` 含对应标签（暖白 2700K / 中性 4000K / 冷白 6500K），`body[data-color]` 一致 | 是 / 否 |
| 功能 | F5 | 「重置视角」按钮与键盘 R 可恢复初始相机位置与 target；键盘 ←/→ 旋转、↑/↓ 缩放可用 | 旋转/缩放后点击 `#reset-view`，读取相机位置等于 `CONFIG.camera.position` 且误差小于 1e-6；画布聚焦时按方向键相机位置发生变化 | 是 / 否 |
| 功能 | F6 | 默认状态可由配置与查询参数覆盖：`?material=metal&color=cool` 加载后选中阳极银与冷白 6500K；未知参数被忽略 | 分别用默认 URL 与 `?material=metal&color=cool` 打开页面，核对 `body.dataset.material`、`body.dataset.color`、`#status`；再用 `?material=gold` 确认回落到默认 `matte` | 是 / 否 |
| 功能 | F7 | 资产 404 或超过 15000 ms 超时、以及 WebGL 不可用时展示错误面板、停止渲染循环、无未捕获异常 | 将 `CONFIG.assets.model` 指向不存在路径后刷新，核对 `body[data-state="error"]`、`#error-panel` 可见、控制台无 uncaught；禁用 WebGL 同理 | 是 / 否 |
| 功能 | F8 | 无障碍：画布可聚焦且带 `aria-label`，按钮均为 `<button type="button">` 且带 `aria-pressed`，状态区 `aria-live="polite"`；`prefers-reduced-motion` 下关闭加载旋转动画与自动旋转 | 核对 DOM 属性；DevTools 模拟 `prefers-reduced-motion: reduce` 后刷新，核对 `.spinner` 无动画且 `controls.autoRotate` 为 false | 是 / 否 |
| 功能 | F9 | 不依赖外部网络：Three.js 与 addons 本地 vendored，无 CDN、无构建、无后端；`file://` 直接打开 `index.html` 自动进入单文件离线版 `solution/standalone.html` | 断网后经由本地静态服务器打开页面功能正常；直接双击 `solution/index.html` 跳转到 `standalone.html` 并可交互；自研源码中无 `http://` 或 `https://` 外部资源引用 | 是 / 否 |

## 定量维度

| 维度 | 编号 | 达标条件 | 判定方式 | 是否达标 |
|---|---|---|---|---|
| 定量 | Q1 | 首屏渲染耗时中位数 < 2000 ms（5 次冷加载取中位数，从模块启动到 `#loading` 隐藏且首帧渲染完成） | 无痕窗口重复 5 次冷加载，记录 `window.__showcase.getMetrics().firstFrameMs` 并取中位数；严格小于 2000 ms 判「是」，恰好 2000 ms 判「否」 | 是 / 否 |
| 定量 | Q2 | 运行期帧率 P95 > 30 fps（60 秒运行期 `requestAnimationFrame` 帧间隔升序 P95 换算，即 P95 帧间隔 < 33.33 ms） | 页面前台运行 60 秒并做至少 20 次交互，读取 `getMetrics().fpsP95`；严格大于 30 判「是」，恰好 30 判「否」 | 是 / 否 |
| 定量 | Q3 | 错误率 < 5%（错误率 = 控制台错误与未捕获异常数 / 交互操作总数；0 交互且 0 错误记为 0%） | 执行脚本：3 次材质切换 + 3 次色温切换 + 1 次重置 + 10 次拖拽 = 17 次交互，记录 `getMetrics().errorRate`；严格小于 0.05 判「是」，恰好 0.05 判「否」 | 是 / 否 |
| 定量 | Q4 | 场景复杂度达标：模型含 ≥ 7 个可命名节点、≥ 3 个材质槽、≥ 500 三角形，GLB 可被 glTF 2.0 解析 | 运行 `python3 scripts/check_deliverable.py` 读取 `manifest.json` 的节点、材质与三角形数量；或核对 `getState().modelNodes.length >= 7` | 是 / 否 |

## 评分与通过规则

- 共 5 条视觉 + 9 条功能 + 4 条定量 = 18 条二值条目。
- 通过：18 条全部为「是」；任一条为「否」则整体不通过，并在评语中写出编号与实测值。
- 复核命令：`python3 scripts/check_deliverable.py`（应输出 `4 passed`）与 `python3 scripts/check_launch.py`（应输出 `launch ok`）。
- 阈值回滚：恢复 `solution/config.js` 中 `CONFIG.metrics` 的默认值 2000 / 30 / 0.05（见 `solution/README.build.md`）。
