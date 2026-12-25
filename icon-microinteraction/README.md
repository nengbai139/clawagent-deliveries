# 图标微交互 · Visual Coding SVG 与动画 · 专家（任务 #02703）

本目录是一道完整的 Visual Coding 创意编程题（一单一件）：场景为**图标微交互**，
难度**专家**。题目、输入素材、参考成品、验收 rubric 四部分齐全，均在本目录内，
纯静态前端实现，无外部账号、数据库、CDN 或真实数据。

## 1. 四部分导航

| 部分 | 路径 | 内容 |
|---|---|---|
| 1. 原始需求 | [`requirements/brief.md`](requirements/brief.md) | 多轮演进需求 R1–R10、边界、输入素材说明。 |
| 2. 输入素材 | [`assets/`](assets/) | `reference.png` 参考图（960×540）、`icons.svg` 4 个自绘 symbol、`LICENSE.assets.md` 来源与授权。 |
| 3. 参考成品 | [`solution/`](solution/) | `index.html` / `styles.css` / `interactions.js` 可运行成品 + `README.build.md`。 |
| 4. 验收 rubric | [`rubric/rubric.md`](rubric/rubric.md) | 视觉 V1–V5、功能 F1–F8、定量 Q1–Q5，每条为「是/否」判定。 |

## 2. 快速开始

在 `icon-microinteraction/` 目录执行：

```bash
cd icon-microinteraction
python3 -m http.server 8000 --bind 127.0.0.1
```

打开 <http://127.0.0.1:8000/solution/> 查看参考成品。
替代路径：`npx serve .`，或直接双击 `solution/index.html`（自动启用内置兜底 symbol）。
详见 [`solution/README.build.md`](solution/README.build.md)。

## 3. 跑测试（交付自检）

```bash
cd icon-microinteraction
python3 -m pytest scripts/test_delivery.py -q
```

7 个 pytest 用例逐个对应 5 条验收标准、静态服务器启动与定量口径可计算性：

| 验收标准 | 测试函数 |
|---|---|
| 标准 1 四部分齐全、单一目录 | `scripts/test_delivery.py::test_four_parts_present` |
| 标准 2 干净环境启动、与原始需求逐条对应 | `scripts/test_delivery.py::test_brief_to_behavior`、`scripts/test_delivery.py::test_static_server_no_console_error` |
| 标准 3 rubric 三维「是/否」判据与定量阈值 | `scripts/test_delivery.py::test_rubric_three_dimensions`、`scripts/test_delivery.py::test_quantitative_thresholds` |
| 标准 4 素材来源与授权覆盖训练/改写 | `scripts/test_delivery.py::test_asset_license_fields` |
| 标准 5 指定场景与题型、不重复 | `scripts/test_delivery.py::test_no_duplicate_title_or_structure` |

定量测量（Node 18+，可选）：

```bash
cd icon-microinteraction
node scripts/measure_interaction.js --json
```

## 4. 目录结构

```text
icon-microinteraction/
├── README.md
├── requirements/brief.md
├── assets/reference.png
├── assets/icons.svg
├── assets/LICENSE.assets.md
├── solution/index.html
├── solution/styles.css
├── solution/interactions.js
├── solution/README.build.md
├── rubric/rubric.md
└── scripts/
    ├── generate_reference.py     # 确定性生成 assets/reference.png（仅标准库）
    ├── measure_interaction.js    # Node 定量测量：3 次长按时长 + 100 帧 P95 + 错误率
    └── test_delivery.py          # 7 个 pytest 交付自检用例
```

## 5. 合规与授权

- 全部素材与代码为本单自绘/原创，来源可追溯；`assets/LICENSE.assets.md` 逐项列明
  许可证（CC0 1.0 / MIT）、可改写=是、可用于训练=是。
- 测试数据与交互事件全部虚构；不含真实生产数据、有效凭证或个人隐私。
