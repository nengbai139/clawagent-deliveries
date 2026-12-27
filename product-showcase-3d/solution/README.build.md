# 参考成品构建与启动说明 · KERN 01（#03800）

本参考成品是**零构建、零 npm install、零 CDN** 的纯静态前端：
只需一个静态文件服务器即可运行；全部依赖（Three.js 0.160.0 + GLTFLoader + BufferGeometryUtils）已 vendored 在 `vendor/`。

## 端口约定

**固定端口 8138**（与 `product-showcase-3d/README.md`、`scripts/verify_delivery.py`、`docs/orders/12811.md` 一致）：

- 启动命令：`python3 -m http.server 8138 --bind 127.0.0.1 --directory product-showcase-3d`
- 连接串 / 访问 URL：`http://127.0.0.1:8138/solution/index.html`

## 三条启动路径

### 路径 A：Python 静态服务器（推荐）

```bash
# 在仓库根目录（product-showcase-3d/ 的上一级）执行
python3 -m http.server 8138 --bind 127.0.0.1 --directory product-showcase-3d
# 浏览器打开 http://127.0.0.1:8138/solution/index.html
```

### 路径 B：npx serve（无 Python 时）

```bash
# 在仓库根目录执行
npx --yes serve@14 product-showcase-3d -l 8138
# 浏览器打开 http://127.0.0.1:8138/solution/index.html
```

### 路径 C：直接双击（file:// 兜底）

直接打开 `solution/index.html` 时，页面检测到 `file:` 协议会自动跳转到 `solution/standalone.html`。
`standalone.html` 是单文件构建：内嵌压缩后的 Three.js + `main.js/config.js/logic.js` 打包脚本 + CSS，
以及 `assets/model.glb` 与三张贴图（base64 data URL），因此双击即可离线运行，不需要服务器。

## 依赖与版本

| 组件 | 版本 / 说明 |
|---|---|
| 运行环境 | 现代浏览器 Chrome 115+ / Firefox 115+，支持 WebGL 与 ES Modules |
| Three.js | 0.160.0（MIT），`solution/vendor/three.module.min.js`；许可证见 `solution/vendor/THREE.LICENSE.txt` |
| GLTFLoader / BufferGeometryUtils | 随 three@0.160.0 官方包 vendored 至 `solution/vendor/addons/` |
| Python（仅验证脚本） | 3.12.3 标准库（`verify_delivery.py` / `build_assets.py` / `check_config_single_source.py` 不依赖第三方包） |
| Node.js（仅逻辑单测 / 重建 standalone） | v26.13.1（`node --test scripts/test_logic.mjs`）；重建 standalone 需 `npx esbuild@0.24.0` |

## 环境变量

**无。** 参考成品运行不需要任何环境变量或账号。
浏览器侧可选 URL 查询参数覆盖（不改文件，见 `config.js` 注释）：

```text
http://127.0.0.1:8138/solution/index.html?autorotate=0&material=walnut&grind=18&zoom=1.4
```

| 查询参数 | 取值 | 默认 |
|---|---|---|
| `autorotate` | `1`/`true` 或 `0`/`false` | `true` |
| `material` | `ceramic` / `walnut` / `steel` | `ceramic` |
| `grind` | `1`–`24` | `12` |
| `zoom` | `0.5`–`2.0` | `1.0` |

## 参数载体与回滚

- **改在哪**：唯一载体是 `solution/config.js`（相机、缩放、旋转、材质、研磨档位、响应式断点 720、性能阈值）。
- **怎么生效**：保存 `config.js` 后**刷新浏览器**即生效；无需构建，静态服务器无需重启。
- **怎么证明没有硬编码**：`python3 scripts/check_config_single_source.py` 词法扫描 `main.js` / `logic.js`，
  只允许结构性数字 `{0,1,2}`，并确认 `main.js` 导入 `./config.js`、`style.css` 不写死 720。
- **回滚**：

```bash
git checkout order-12811 -- product-showcase-3d/solution/config.js
```

默认值（回滚值）摘要：`responsive.compactBreakpointPx=720`、`zoom.min=0.5`、`zoom.max=2.0`、
`camera.baseDistance=5.2`（`minDistance=2.6` / `maxDistance=10.4`）、`grind.min=1` / `max=24` / `default=12`、
`rotation.wrapAtDeg=360`、`performance.rotateLatencyMedianBudgetMs=50`、`frameP95BudgetMs=33.4`、
`errorRateBudget=0.01`、`frameSampleCount=120`、`p95Rank=95`、`dragSampleCount=5`、`maxFrameIntervalMs=250`。
完整列表与说明见 `docs/orders/12811.md` §4。

## 关键实现文件

| 文件 | 职责 |
|---|---|
| `index.html` | 页面结构：canvas、材质按钮容器、研磨滑块、自动旋转/重置按钮、telemetry、ARIA 标签、importmap、file:// 跳转 |
| `styles.css` | 暖色深色主题、`body.is-compact` 紧凑布局、`:focus-visible` 2px 描边、`body.reduced-motion` 禁用动效 |
| `config.js` | 唯一可调参数载体（冻结对象） |
| `logic.js` | 纯函数：`wrapDegrees`、`applyDragRotation`、`zoomBy`、`materialAfterTextureError`、`grindDialDegrees`、`summarizePerformance` 等 |
| `main.js` | Three.js 场景、指针/滚轮/键盘交互、`rotateProduct()` / `zoomProduct()` / `switchMaterial()`、`window.__showcase` |
| `standalone.html` | 单文件兜底（由 `scripts/build_standalone.py` 生成，随包提交，评审无需重新构建） |

## 重新生成（开发者可选）

```bash
# 重新生成确定性素材（需 Python 3；两次运行字节一致）
python3 scripts/build_assets.py

# 重新生成 solution/standalone.html（需 Node.js + npx esbuild）
python3 scripts/build_standalone.py
```

## 交付自检

```bash
# 在 product-showcase-3d/ 目录下执行（纯标准库）
python3 scripts/verify_delivery.py
```

8 项断言：四部分齐全、干净副本静态服务器可启动且无外链、rubric 三维是/否、素材授权表完整、
场景题型不重复、素材有效且可重建、参数单源 + standalone 自包含 + 端口文档一致、交互契约与无障碍。
