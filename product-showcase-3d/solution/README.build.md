# 参考成品 · 构建与启动说明（solution/README.build.md）

## 1. 技术栈与依赖

| 项 | 版本 / 说明 |
|---|---|
| 渲染 | 浏览器原生 WebGL + **Three.js 0.160.0**（本地 vendored 于 `solution/vendor/`，MIT） |
| 模块 | 浏览器原生 ES Modules + `<script type="importmap">`，**无打包、无 npm install、无 CDN** |
| 模型加载 | `GLTFLoader`（r160，本地 vendored）加载 `assets/product.glb` |
| 交互 | `OrbitControls`（r160，本地 vendored）：拖拽旋转、滚轮缩放 |
| 样式 | 原生 CSS（`solution/style.css`），无 CSS 框架 |
| 启动 | 任意静态文件服务器（Python 3 标准库 / `npx serve` / 单文件直开） |
| 验证脚本 | Python 3.11+ 标准库（`scripts/verify_delivery.py`，无第三方依赖） |
| 逻辑单测（可选） | Node.js ≥ 18（`node --test scripts/test_logic.mjs`；仅开发期/复核用，运行页面不需要 Node） |

> 运行参考成品**只需要一个静态文件服务器**；`npx serve` 与单文件路径无需任何安装。
> 仓库里的 `package.json` 仅声明 `"type": "module"` 供 Node 逻辑单测加载 ESM，不是 npm 工程、没有依赖。

## 2. 三条启动路径（任选其一）

### 路径 A：Python 静态服务器（推荐，端口 8137）

在仓库根目录执行：

```bash
python3 -m http.server 8137 --bind 127.0.0.1 --directory product-showcase-3d
```

打开 **http://127.0.0.1:8137/solution/index.html**

> 端口固定为 **8137**（与 `docs/orders/12808.md`、`scripts/verify_delivery.py` 文档中的连接串一致）。
> 如 8137 被占用，可换端口，但请保持 URL 中端口与启动命令一致。

### 路径 B：`npx serve`（无需全局安装）

在仓库根目录执行：

```bash
npx --yes serve@14 product-showcase-3d -l 8137
```

打开 **http://127.0.0.1:8137/solution/index.html**

### 路径 C：直接双击（file://，单文件离线版）

直接双击 `product-showcase-3d/solution/index.html`（或 `standalone.html`）。
`index.html` 检测到 `file:` 协议会自动跳转到 `solution/standalone.html`——该文件由
`scripts/build_standalone.py` 预生成：Three.js、交互逻辑、`product.glb` 与三张贴图全部内嵌，
**零外部请求**，因此不受 `file://` 的 ES Module CORS 限制。

> `standalone.html` 是生成物；源码以 `index.html` + `main.js` + `config.js` + `logic.js` + `style.css` 为准。

## 3. 页面操作

| 操作 | 方式 | 可观察结果 |
|---|---|---|
| 旋转 | 鼠标左键/单指拖拽画布 | OrbitControls 环绕；`state().azimuthRad` 变化 |
| 缩放 | 滚轮/双指捏合 | 相机距离在 `2.2–6.5` 间；`state().cameraDistance` 变化 |
| 切换材质 | 底部「陶瓷白 / 拉丝铝 / 水磨石」按钮或按键 `1/2/3` | `body` 贴图/颜色、`accent` 点缀色切换；状态文本更新 |
| 光照开关 | 「主光」按钮或按键 `L` | 主 `DirectionalLight.visible` 切换；按钮 `aria-pressed` 更新 |
| 复位视角 | 「复位视角」按钮或按键 `R` | 相机回到初始位置与目标点 |
| 响应式 | 将视口宽度缩到 ≤ 768px | `body.is-compact`、控件栏纵向重排、按钮全宽 |
| 减少动态 | 系统/DevTools 开启 `prefers-reduced-motion: reduce` | 自动旋转关闭、`body.reduced-motion` |
| 运行时覆盖 | URL 加 `?autorotate=0&light=0&material=ceramic` | 不改文件即可回滚到指定表现 |

## 4. 配置与回滚

- **唯一参数文件**：`solution/config.js`（相机、光照、材质选项、断点 768、性能阈值与口径、快捷键）。
- **生效方式**：改完保存后**刷新浏览器**即可，无需构建、无需重启静态服务器。
- **没有硬编码的证明**：`python3 scripts/check_config_single_source.py`
  （剥离注释/字符串后扫描 `main.js`、`logic.js` 的数字字面量，除结构性 `{0,1,2}` 外为 0 个；`style.css` 不含 768）。
- **回滚**：
  ```bash
  git checkout order-12808 -- product-showcase-3d/solution/config.js
  ```
  默认值：`compactBreakpointPx=768`、`frameSampleCount=100`、`p95Rank=95`、`dragSampleCount=5`、
  `rotateLatencyMedianBudgetMs=50`、`frameP95BudgetMs=33.4`、`errorRateBudget=0.01`、
  `maxFrameIntervalMs=250`、`materials.defaultId=ceramic`、`lighting.defaultOn=true`、`camera.minDistance=2.2`、
  `camera.maxDistance=6.5`。

## 5. 定量口径与自动复核

浏览器控制台：

```js
window.__showcase.state();      // 材质 / 光照 / 布局 / 相机 / 材质 slot 名
window.__showcase.snapshot();   // medianDragLatencyMs / p95FrameMs / errorRate / meets.*
```

- 旋转延迟中位数：最近 5 次拖拽延迟的中位数，预算 ≤ 50 ms；
- 帧间隔 P95：最近 100 帧 `requestAnimationFrame` 间隔升序第 95 位，预算 ≤ 33.4 ms；
- 错误率：异常帧（> 250 ms / 负值 / NaN）/ 总帧，预算 ≤ 1%。

## 6. 静态自检与单测（开发期）

```bash
cd product-showcase-3d
python3 scripts/verify_delivery.py            # 7 项交付断言（含临时静态服务器实测）
python3 scripts/check_config_single_source.py # 参数单源扫描
node --test scripts/test_logic.mjs            # 纯函数口径单测（10 项）
node scripts/smoke_standalone.mjs             # standalone.html 在 stub DOM 下执行 smoke
```

重新生成素材 / standalone（可选，需要 Python 3.11+；standalone 额外需要 Node `npx`）：

```bash
python3 scripts/build_assets.py
python3 scripts/build_standalone.py
```
