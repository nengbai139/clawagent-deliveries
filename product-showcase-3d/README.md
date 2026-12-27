# product-showcase-3d · KERN 01 3D 产品展示题包

> 订单：`12811` ｜ 题号：`#03800` ｜ 场景：产品展示 ｜ 题型：Visual Coding 3D 场景 ｜ 难度：中等
> 客户：Fieldnote Supply（虚构）｜ 产品：KERN 01 手摇咖啡磨豆机（虚构）
> 本目录是一道**完整可评审题目**：原始需求、输入素材、参考成品、验收 rubric 四部分齐全；
> 全部素材为程序化自建（CC0-1.0），不含真实数据或受限第三方素材。

## 目录结构

```text
product-showcase-3d/
├── README.md                      # 本文件：题目说明、启动与验收入口
├── meta.json                      # 订单/题号/场景/素材哈希/模型节点与材质统计
├── package.json                   # 仅用于 Node 逻辑单测（无第三方依赖）
├── requirements/
│   └── brief.md                   # 原始需求（两轮演进、编号约束 R1.1–R2.8、边界）
├── assets/
│   ├── reference.png              # 视觉参考图（960×540）
│   ├── model.glb                  # glTF 2.0 模型（9 个命名节点、3 个材质槽）
│   ├── textures/
│   │   ├── ceramic-mist.png       # 256×256 晨雾白陶瓷漫反射贴图
│   │   ├── walnut-grain.png       # 256×256 胡桃木纹贴图
│   │   └── brushed-steel.png      # 256×256 拉丝钢贴图
│   └── LICENSE.assets.md          # 素材来源、许可证、可改写/可训练、SHA-256
├── solution/
│   ├── index.html                 # 页面结构：canvas、材质按钮、滑块、ARIA 标签、importmap
│   ├── styles.css                 # 响应式（body.is-compact）与 :focus-visible 2px 焦点样式
│   ├── config.js                  # 唯一可调参数载体（单源配置）
│   ├── logic.js                   # 纯函数口径（旋转回绕 / 缩放限幅 / 定量统计）
│   ├── main.js                    # 3D 场景与交互（rotateProduct / zoomProduct / switchMaterial）
│   ├── standalone.html            # 单文件兜底（file:// 双击直开，内嵌模型/贴图/three）
│   ├── README.build.md            # 构建与启动说明（固定端口 8138）
│   └── vendor/                    # Three.js 0.160.0（MIT，本地 vendored，无 CDN）
├── rubric/
│   └── rubric.md                  # 视觉 V1–V5 / 功能 F1–F6 / 定量 Q1–Q3，每条 □ 是 □ 否
└── scripts/
    ├── build_assets.py            # 确定性重建全部素材（纯标准库）
    ├── build_standalone.py        # 生成 solution/standalone.html（开发者用，需 npx esbuild）
    ├── check_config_single_source.py  # 单源配置数字字面量扫描
    ├── verify_delivery.py         # 交付自检：8 项断言（纯标准库）
    ├── verify_all.sh              # 零安装一键自检（8 断言 + 单源扫描 + 12 单测 + smoke）
    ├── test_logic.mjs             # Node 纯函数单测（12 项）
    └── smoke_standalone.mjs       # standalone.html stub DOM 冒烟
```

## 四部分索引

| # | 部分 | 路径 | 内容 |
|---|---|---|---|
| 1 | 原始需求 | `requirements/brief.md` | 两轮演进：第 1 轮基础展示 + 360° 旋转 + 缩放 + 材质；第 2 轮研磨档位、自动旋转、失败回退、响应式、无障碍、定量口径 |
| 2 | 输入素材 | `assets/` | `reference.png`、`model.glb`、`textures/` 三张贴图、`LICENSE.assets.md` |
| 3 | 参考成品 | `solution/` | `index.html` / `styles.css` / `config.js` / `logic.js` / `main.js` / `standalone.html` / `vendor/` / `README.build.md` |
| 4 | 验收 rubric | `rubric/rubric.md` | 视觉 5 条、功能 6 条、定量 3 条；每条含达标条件、判定方式与 □ 是 □ 否 |

## 快速开始（干净环境，无需安装 Python 包）

**固定端口 8138**（`README.build.md`、`scripts/verify_delivery.py` 与 `docs/orders/12811.md` 三方一致）：

```bash
# 在仓库根目录执行（product-showcase-3d/ 的上一级）
python3 -m http.server 8138 --bind 127.0.0.1 --directory product-showcase-3d
# 浏览器打开：http://127.0.0.1:8138/solution/index.html
```

替代启动路径：

```bash
npx --yes serve@14 product-showcase-3d -l 8138
# 或直接双击 product-showcase-3d/solution/index.html（file:// 自动跳转 solution/standalone.html）
```

运行要求：现代浏览器 Chrome 115+ / Firefox 115+（需 WebGL + ES Modules 支持）；无后端、无数据库、无账号、
无 CDN、无构建步骤；Three.js `0.160.0` 位于 `solution/vendor/`，断网可运行。

## 验证命令（在 `product-showcase-3d/` 目录下执行）

零安装（只需 `python3` 标准库与 `node`，不需要 `pip install` / `npm install`）：

```bash
sh scripts/verify_all.sh                      # 一键跑完下面 4 项
python3 scripts/verify_delivery.py            # 8 项交付断言，默认端口 8138
python3 scripts/check_config_single_source.py # 参数单源扫描
node --test scripts/test_logic.mjs            # 12 项纯函数单测
node scripts/smoke_standalone.mjs             # standalone.html stub DOM 冒烟
```

更多启动细节、参数载体与回滚、逐条验收对应与原始测试输出见仓库的 `docs/orders/12811.md`。
