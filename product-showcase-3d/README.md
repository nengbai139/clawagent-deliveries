# product-showcase-3d · HALO 01 3D 产品展示题包

> 题号：`#03803` ｜ 订单：`12814` ｜ 场景：产品展示 ｜ 题型：Visual Coding 3D 场景 ｜ 难度：中等
> 客户：Lumen Atelier（虚构）｜ 产品：HALO 01 桌面氛围灯（虚构）
> 本目录是一道**完整可评审题目**：原始需求、输入素材、参考成品、验收 rubric 四部分齐全，全部素材为程序化自建（CC0-1.0）。

## 目录结构

```text
product-showcase-3d/
├── README.md                      # 本文件：题目说明、启动与验收入口
├── manifest.json                  # 题号/场景/素材哈希/模型节点与三角面统计
├── package.json                   # 仅用于 Node 逻辑测试（无第三方依赖）
├── requirements/
│   └── brief.md                   # 原始需求（两轮演进、编号约束 R1.1–R2.8、边界）
├── assets/
│   ├── reference.png              # 视觉参考图（1200×800）
│   ├── product-model.glb          # glTF 2.0 模型（9 个命名网格节点、3 个材质槽）
│   ├── texture-diffuse.png        # 可平铺中性微颗粒漫反射贴图（512×512）
│   └── LICENSE.assets.md          # 素材来源、许可证、可改写/可训练、SHA-256
├── solution/
│   ├── index.html                 # 页面骨架、importmap、错误面板与 HUD
│   ├── styles.css                 # 响应式布局（768px / 480px）、加载态、错误态
│   ├── config.js                  # 唯一参数载体（CONFIG）与回滚默认值
│   ├── metrics.js                 # P95 / 错误率 / 阈值判定纯函数
│   ├── main.js                    # 场景初始化、加载、交互、材质/色温、错误处理
│   ├── standalone.html            # 单文件离线版（file:// 直接双击可用）
│   ├── README.build.md            # 构建/配置/回滚/实测方法
│   └── vendor/                    # Three.js r160 本地 vendored（MIT，无 CDN）
├── rubric/
│   └── rubric.md                  # 视觉 5 + 功能 9 + 定量 4 = 18 条二值 rubric
└── scripts/
    ├── build_assets.py            # 固定种子重建全部素材与 manifest/LICENSE
    ├── build_standalone.py        # 用 esbuild 生成 standalone.html
    ├── check_deliverable.py       # 静态自检（4 项，输出 4 passed）
    ├── check_launch.py            # 启动静态服务器 + 无头浏览器验收（输出 launch ok）
    ├── check_logic.mjs            # Node 逻辑单测（9 条）
    └── standalone_entry.js        # standalone 打包入口
```

## 快速开始

环境要求：Python 3.11+（验证机为 3.12.3，`check_*.py` 只用标准库，**无需 pip install**）；浏览器 Chrome 115+ 或 Firefox 115+（需 WebGL 2 / ES Modules）；Node.js 20+ 仅用于逻辑测试与重建 `standalone.html`。

### 启动参考成品（推荐，固定端口 8000）

```bash
cd product-showcase-3d
python3 -m http.server 8000 --bind 127.0.0.1
# 浏览器打开：http://127.0.0.1:8000/solution/index.html
```

### 替代启动路径

```bash
# 1) Node 静态服务器（需可联网获取 serve 包；无外部网络时请用上面 Python 方式）
npx serve -l 8000 product-showcase-3d

# 2) 直接双击 solution/index.html（file:// 协议）：自动跳转到单文件 solution/standalone.html
#    该文件已内联 Three.js、模型、贴图与样式，无需服务器与网络
```

> 端口在 README、`solution/README.build.md`、`scripts/check_launch.py` 与测试中统一为 **8000**。

## 验证入口

```bash
# 静态交付自检：目录四部分、资产结构、rubric、授权、哈希、配置载体（输出 4 passed）
python3 product-showcase-3d/scripts/check_deliverable.py

# 启动静态服务器 + 无头浏览器加载参考成品（输出 launch ok）
python3 product-showcase-3d/scripts/check_launch.py

# 素材可复现校验（固定种子，逐字节一致）
python3 product-showcase-3d/scripts/build_assets.py --check

# 指标/配置纯逻辑单测（Node，无第三方依赖）
node --test product-showcase-3d/scripts/check_logic.mjs
```

## 四部分对照（验收标准 1）

| 部分 | 路径 | 说明 |
|---|---|---|
| 原始需求 | `requirements/brief.md` | 两轮演进：第一轮 3D 展示/旋转缩放/三材质/加载态；第二轮色温、响应式、错误态加固、无障碍、定量口径、离线降级 |
| 输入素材 | `assets/` | `reference.png`、`product-model.glb`、`texture-diffuse.png`、`LICENSE.assets.md` |
| 参考成品 | `solution/` | 可运行 Three.js 页面 + 单文件离线版 + 构建说明 + 本地 vendored Three.js |
| 验收 rubric | `rubric/rubric.md` | 视觉 5 条 / 功能 9 条 / 定量 4 条，每条均为「是 / 否」二值判定 |

## 参数与配置

全部可调参数集中在 `solution/config.js` 的 `CONFIG`（资产路径、相机、光照、材质与色温预设、断点、性能阈值、加载超时）；改完**刷新页面即生效**，无需构建或重启。默认值与回滚值见 `solution/README.build.md` 的「配置与回滚」表。`scripts/check_deliverable.py` 第 4 项会扫描 `main.js`，确认未硬编码配色、资产路径、断点与阈值。

## 素材来源与授权

`assets/` 下三个文件全部由 `scripts/build_assets.py` 以固定种子 `SEED=3803` 程序化生成，无外部下载、无真实商品数据、无个人隐私、无有效凭证，许可证 **CC0-1.0**，明确允许改写与 AI 训练；逐项来源、SHA-256 与说明见 `assets/LICENSE.assets.md`。Three.js r160 为 MIT 许可，随包 vendored 于 `solution/vendor/`。

## 题号与去重

- 本题号 `#03803`、产品 `HALO 01 桌面氛围灯`、slug `halo-01-desk-lamp`，需求、参考图、模型、贴图与参考成品均在本单独立制作。
- 与同类产品展示题（如其他订单的桌面音箱题目）在文件名、产品设定、参考图与模型结构上均不重复；`scripts/check_deliverable.py` 第 4 项会检查冲突标识与独立哈希。
