# #03797 · AURA Mini 3D 产品展示（Visual Coding 3D 场景 · 中等）

一道完整的「产品展示 · Visual Coding 3D 场景 · 中等」题：用浏览器原生 WebGL / Three.js 0.160.0
实现可旋转、可缩放、可切换材质与光照的产品展示页。产品、模型、贴图、参考图均为**虚构自建**（CC0-1.0），
不含真实数据或第三方受限素材。

| 元数据 | 值 |
|---|---|
| 订单号 | 12808 |
| 题号 | #03797 |
| 场景 / 题型 / 难度 | 产品展示 / Visual Coding 3D 场景 / 中等 |
| 目录 | `product-showcase-3d/`（四部分都在本目录内） |

## 四部分索引

| # | 部分 | 路径 | 内容 |
|---|---|---|---|
| 1 | 原始需求 | `requirements/brief.md` | 自然语言需求，含第 1 轮基础展示 + 第 2 轮材质/光照/响应式/定量口径演进，以及边界条件 |
| 2 | 输入素材 | `assets/` | `product.glb`、`textures/{ceramic,brushed-metal,terrazzo}.png`、`reference.png`、`LICENSE.assets.md` |
| 3 | 参考成品 | `solution/` | `index.html` / `main.js` / `logic.js` / `config.js` / `style.css` / `standalone.html` / `vendor/` / `README.build.md` |
| 4 | 验收 rubric | `rubric/rubric.md` | 视觉 V1–V5、功能 F1–F6、定量 Q1–Q3，逐条「是/否」可勾选判据 |

## 快速开始

在仓库根目录：

```bash
python3 -m http.server 8137 --bind 127.0.0.1 --directory product-showcase-3d
# 打开 http://127.0.0.1:8137/solution/index.html
```

替代路径：`npx --yes serve@14 product-showcase-3d -l 8137`；或直接双击 `solution/index.html`
（自动跳转单文件离线版 `solution/standalone.html`）。详见 `solution/README.build.md`。
**不需要 npm install、不需要构建、不访问 CDN。**

## 验证命令

```bash
cd product-showcase-3d
python3 scripts/verify_delivery.py            # 7 项交付断言（四部分/启动/rubric/授权/场景/素材/配置）
python3 scripts/check_config_single_source.py # 参数单源扫描（main.js/logic.js 无阈值硬编码）
node --test scripts/test_logic.mjs            # 定量口径纯函数单测 10 项
node scripts/smoke_standalone.mjs             # standalone.html stub DOM smoke
```

仓库级 pytest（`tests/showcase3d/test_showcase_delivery.py`）把上述检查与验收标准逐条绑定，
运行方式与真实输出见 `docs/orders/12808.md`。

## 环境与版本

- 交付验证环境：Linux x86_64，Python 3.12.3，pytest（见 `docs/orders/12808.md` 实测输出），Node.js v26.13.1。
- 参考成品运行时：现代浏览器（支持 WebGL2 + ES Modules 的 Chrome/Edge/Firefox/Safari 近两年版本）；
  无后端、无数据库、无外部网络请求。
- 第三方库：Three.js 0.160.0（MIT，`solution/vendor/THREE.LICENSE.txt`）。

## 素材与授权

全部素材自建、CC0-1.0、允许改写与 AI 训练；逐文件来源/许可证/可改写/可训练见 `assets/LICENSE.assets.md`。
`scripts/build_assets.py` 固定种子可重建模型、贴图与参考图。
