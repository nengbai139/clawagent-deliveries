# Prism Orbit 加载动画 · Visual Coding SVG 与动画（订单 11620 / #02609）

一道完整的「加载动画 · Visual Coding SVG 与动画 · 中等」题目，包含原始需求、输入素材、参考成品与验收 rubric 四部分，全部位于本 `loading-animation/` 目录。

## 目录结构

```text
loading-animation/
├── README.md                       # 本文件：场景概述、目录、启动与验收入口
├── requirements/
│   └── brief.md                    # 原始需求（含第 1 / 2 轮演进、约束、边界、独立制作声明）
├── assets/
│   ├── reference.png               # 自绘参考图（960×600，由 scripts/generate_reference_png.py 生成）
│   ├── spinner.svg                 # 自绘 SVG 图形素材（圆形轨道 + 三段圆弧）
│   └── LICENSE.assets.md           # 素材来源、许可证、允许训练与改写说明
├── solution/
│   ├── index.html                  # 页面骨架：#loading-overlay / #spinner / #replay-btn / #toggle-motion-btn
│   ├── styles.css                  # 深色主题、@keyframes spin/segment、减弱动态、响应式
│   ├── animation.js                # startLoading / replay / toggleMotion / collectFrameStats
│   └── README.build.md             # 三种启动路径、观察点、参数载体与回滚
└── rubric/
    └── rubric.md                   # 视觉 / 功能 / 定量三维，逐行是/否判据
```

## 场景概述

深色背景的深空感加载界面：200×200 SVG 圆形轨道上有青蓝、琥珀、紫罗兰三段圆弧环绕旋转，中央实时显示加载百分比，下方为状态文案、进度条与性能指标面板。支持重播、减弱动态开关、`prefers-reduced-motion` 自动适配与 375px 小屏响应式。

## 快速开始

无需构建、无需安装依赖；任意静态文件服务器即可（端口 8000）：

```bash
cd loading-animation
python3 -m http.server 8000 --directory solution
# 浏览器打开 http://127.0.0.1:8000/
```

替代路径：`npx serve loading-animation/solution -l 8000`，或直接双击打开 `loading-animation/solution/index.html`。

在仓库根目录运行验收检查（纯标准库，无需数据库/网络/账号）：

```bash
python3 scripts/verify_loading_animation.py
```

pytest 测试（本单为纯前端交付，测试不依赖仓库其他订单的 Python 依赖；若已安装 `requirements.txt` 的测试依赖，可去掉 `--noconftest`）：

```bash
python3 -m pytest --noconftest tests/visual_coding/test_loading_animation.py -v
```

## 验收标准 ↔ 测试对照

| 验收标准 | 对应文件 | 对应测试 |
|---|---|---|
| 1. 四部分齐全放一个目录 | `requirements/brief.md`、`assets/`、`solution/`、`rubric/rubric.md` | `tests/visual_coding/test_loading_animation.py::test_acceptance1_complete_four_parts_in_single_directory` |
| 2. 参考成品干净环境可启动并与需求逐条对应 | `solution/*`、`solution/README.build.md` | `tests/visual_coding/test_loading_animation.py::test_acceptance2_clean_env_starts_and_matches_brief` |
| 3. rubric 视觉/功能/定量各有是/否判据 | `rubric/rubric.md` | `tests/visual_coding/test_loading_animation.py::test_acceptance3_rubric_three_dimensions_yes_no` |
| 4. 素材来源与授权覆盖训练并允许改写 | `assets/LICENSE.assets.md`、`assets/*` | `tests/visual_coding/test_loading_animation.py::test_acceptance4_assets_license_allows_training_and_rewrite` |
| 5. 属指定场景不与其他单重复 | `requirements/brief.md`、`loading-animation/README.md` | `tests/visual_coding/test_loading_animation.py::test_acceptance5_scene_and_uniqueness_no_duplicate` |
| 验证脚本 4 项检查通过 | `scripts/verify_loading_animation.py` | `tests/visual_coding/test_loading_animation.py::test_verify_script_reports_4_passed` |
