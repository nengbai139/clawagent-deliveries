# 原始需求 · AURA Mini 3D 产品展示页

> 题号：#03797 ｜ 场景：产品展示 ｜ 题型：Visual Coding 3D 场景（Three.js / WebGL） ｜ 难度：中等
> 产品与全部素材均为虚构自建（见 `assets/LICENSE.assets.md`），不含真实商品数据、个人隐私或有效凭证。

## 背景

AURA Mini 是一款虚构的桌面智能音箱。品牌方要在官网落地页放一个**纯前端、可交互的 3D 产品展示页**：
用户打开页面就能看到一个可旋转、可缩放的音箱模型，并能切换材质、开关主光。
本需求由两轮演进组成：第 1 轮先让模型“立起来、能转能缩”，第 2 轮补齐材质、光照、响应式、
无障碍与可量化的性能验收口径。

## 第 1 轮：基础 3D 展示

1. 在浏览器中加载 `assets/product.glb`（单 mesh、材质 slot 为 `body` 与 `accent`），
   在深色背景上居中展示，带柔和落地阴影。
2. **拖拽旋转**：按住画布拖动可环绕产品旋转（OrbitControls，带阻尼）。
3. **滚轮缩放**：滚轮/双指缩放相机，距离受限于 `minDistance` / `maxDistance` 之间。
4. 页面提供产品名 `AURA Mini`、题号 `#03797` 与操作提示。
5. 不引入后端服务、不调用真实商品接口、不依赖 CDN；Three.js 本地 vendored，任意静态文件服务器可启动。
6. 错误兜底：模型或 WebGL 不可用时显示明确中文错误提示，不得白屏或抛未捕获异常。

## 第 2 轮演进：材质、光照、响应式与定量口径

在第 1 轮交付上追加以下要求（不得破坏第 1 轮行为）：

1. **材质切换**：提供三种材质选项——陶瓷白（ceramic）、拉丝铝（metal）、水磨石（terrazzo），
   分别对应 `assets/textures/ceramic.png`、`brushed-metal.png`、`terrazzo.png`。
   点击按钮后产品 `body` 材质切换贴图、基础色、粗糙度与金属度，`accent` 材质切换点缀色；
   当前选中按钮 `aria-pressed="true"`，状态文本同步显示当前材质。
2. **光照开关**：按钮与快捷键 `L` 控制主平行光（`DirectionalLight`）可见性；
   按钮 `aria-pressed` 与状态文本同步反映“主光：开/关”，关闭后产品仍可见（环境光与补光保留）。
3. **键盘与复位**：数字键 `1/2/3` 切换材质，`R` 复位视角；按钮焦点态可见（`:focus-visible`）。
4. **响应式**：`window.innerWidth ≤ 768px` 时命中紧凑布局——底部控件栏纵向重排，按钮全宽，
   无横向滚动条；宽屏恢复横向排列。断点值只在 `solution/config.js` 维护。
5. **减少动态**：`prefers-reduced-motion: reduce` 命中时禁用自动旋转，并给 `body` 加 `reduced-motion` 类；
   系统偏好变化时实时响应。
6. **状态可观察**：控制栏显示状态文本与性能遥测（旋转延迟中位数、帧间隔 P95、异常帧率）；
   `window.__showcase.state()` 与 `window.__showcase.snapshot()` 暴露可复核状态与定量结果。
7. **定量性能口径**（三项均须给出是/否达标）：
   - **旋转响应延迟**：拖拽触发后到下一渲染帧的延迟，取最近 5 次拖拽的中位数，阈值 ≤ 50 ms；
   - **帧间隔 P95**：取最近 100 帧 `requestAnimationFrame` 帧间隔升序排列后的第 95 位，阈值 ≤ 33.4 ms；
   - **错误率**：异常帧 / 总帧；帧间隔 > 250 ms、负值或 NaN 记为异常帧，阈值 ≤ 1%。
8. **离线兜底**：除 `python -m http.server` / `npx serve` 外，还需提供单文件版本以支持直接双击打开
   （`solution/standalone.html`，无外部请求；`solution/index.html` 在 `file:` 协议下自动跳转）。

## 输入素材

| 文件 | 说明 |
|---|---|
| `assets/product.glb` | 自建产品模型：单 mesh `AuraMini`，两个 primitive，材质 slot `body` / `accent`，无外部引用 |
| `assets/textures/ceramic.png` | 256×256 陶瓷白漫反射贴图 |
| `assets/textures/brushed-metal.png` | 256×256 拉丝铝漫反射贴图 |
| `assets/textures/terrazzo.png` | 256×256 水磨石漫反射贴图 |
| `assets/reference.png` | 960×540 设计参考图（构图、配色、三种材质色板） |
| `assets/LICENSE.assets.md` | 素材来源与授权表（来源 / 许可证 / 可改写 / 可训练） |

全部素材由 `scripts/build_assets.py` 以固定种子程序化生成，可逐字节/逐像素重建；
参考成品见 `solution/`，验收判据见 `rubric/rubric.md`。

## 边界条件（明确不做）

- 不做后端接口、账号体系、真实商品数据或支付；
- 不做多语言切换（界面固定中文 + 英文品牌名）；
- 不输出移动端原生应用，不做设计源文件（PSD/Figma）转换；
- 不引入 CDN、在线字体或运行时 npm 安装；不引入需要构建步骤的框架；
- 第 1 轮已确认的交互与布局不得因第 2 轮改动回退。

## 交付与验收

- 四部分齐全：本文件（原始需求）、`assets/`（输入素材）、`solution/`（参考成品 + 构建说明）、
  `rubric/rubric.md`（视觉 / 功能 / 定量三维是/否判据）。
- 参考成品在干净目录仅用静态服务器即可启动；`solution/README.build.md` 给出三条启动路径。
- 定量结果按上节第 7 条口径，由 `window.__showcase.snapshot()` 读取并对照 rubric 判定。
