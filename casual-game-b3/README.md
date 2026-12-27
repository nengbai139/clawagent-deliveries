# casual-game-b3 · B3 可运行游戏工程（休闲小品 · 专家）

版本：`1.0.0`（见 `VERSION`）｜本单交付：1 套自研三消休闲小品工程，含源码、素材、版本历史、设计草案、游玩轨迹与试玩评审。

## 1. 技术栈

| 项 | 选型 |
|---|---|
| 语言 | Python 3.10+（实测 Python 3.12.3 / Linux） |
| 核心玩法 | 纯标准库（`random` / `json` / `dataclasses`），无第三方运行时依赖 |
| 窗口渲染 | Pygame >= 2.5（可选；仅交互窗口模式使用，headless 模式不导入 pygame） |
| 测试 | pytest >= 7.4（实测 pytest 9.2.0） |
| 数据载体 | JSON（关卡/素材/轨迹/评审）+ Markdown（说明/设计/变更/授权） |
| 版本管理 | Git；版本号唯一来源 `VERSION` |

## 2. 快速开始

```bash
cd casual-game-b3
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 main.py --headless --scenario all --evidence-out /tmp/b3-evidence
```

- 不传 `--headless` 时：若检测到 pygame 与显示环境则打开窗口手动游玩；否则自动回退 headless（stderr 打印 `[renderer] 未检测到 pygame 或显示环境，回退 headless 模式。`）。
- `python3 main.py --list-scenarios` 列出 3 个关卡场景；`python3 main.py --version` 打印版本。
- 轨迹/评审输出目录默认 `evidence/`（可用 `--evidence-out` 或 `B3_EVIDENCE_DIR` 覆盖）。

## 3. 目录结构

```text
casual-game-b3/
├── main.py                     # 根入口（等价 python -m src.main）
├── VERSION                     # 版本号 1.0.0
├── requirements.txt            # pygame（可选）+ pytest
├── pyproject.toml              # pytest 配置（testpaths=src/tests）
├── README.md                   # 本文件：结构、格式、配置、复现
├── DESIGN_DRAFT.md             # 设计草案
├── ASSETS_LICENSE.md           # 素材/代码来源与授权表
├── CHANGELOG.md                # 版本历史（版本号/提交哈希/日期/变更/场景）
├── LICENSE                     # 代码 MIT 许可证
├── assets/
│   ├── levels.json             # 3 个关卡场景配置
│   ├── tileset.json            # 5 色方块配色与尺寸
│   └── logo.svg                # 自创工程标识
├── src/
│   ├── main.py                 # CLI 入口与模式选择
│   ├── config.py               # 环境变量配置（唯一默认值来源）
│   ├── version.py              # 读取 VERSION
│   ├── board_controller.py     # BoardController：棋盘生成/交换/可行步
│   ├── match_resolver.py       # MatchResolver：三连判定/计分/下落/连锁
│   ├── input_recorder.py       # InputRecorder：操作/画面/结果三要素录制
│   ├── game_scene.py           # GameScene：启动→游戏→结束→退出状态机
│   ├── playtest_review.py      # 合成测试玩家评审与 Bug 复现
│   ├── evidence_writer.py      # 轨迹/评审/映射/汇总落盘
│   ├── renderer.py             # 可选 Pygame 窗口渲染
│   └── tests/
│       ├── test_core.py        # 核心玩法/配置/可复现性
│       └── test_acceptance.py  # 验收标准 1–4 断言
└── evidence/
    ├── trajectory_level_01_sprout.json
    ├── trajectory_level_02_blossom.json
    ├── trajectory_level_03_harvest.json
    ├── playtest_reviews.json
    ├── version_scenario_map.json
    └── run_summary.json
```

## 4. 交付物格式说明

| 类别 | 路径 | 格式 / 关键字段 | 说明 |
|---|---|---|---|
| 源码 | `src/` | Python 3.10+ 模块；`GameScene`/`BoardController`/`MatchResolver`/`InputRecorder` | 可运行三消工程与测试 |
| 素材 | `assets/levels.json`、`assets/tileset.json`、`assets/logo.svg` | JSON / SVG | 3 关卡配置、5 色配色、自创标识 |
| 版本历史 | `CHANGELOG.md` | 表列：版本号、提交哈希、日期、变更内容、关联场景 | 关联 `1.0.0` 与 3 个场景 |
| 设计草案 | `DESIGN_DRAFT.md` | Markdown | 玩法、状态机、关卡、轨迹/评审 schema |
| 游玩轨迹 | `evidence/trajectory_*.json` | `version`,`scenario`,`frame_interval_ms`,`frame_count`,`frames[]`；每帧含 `version`,`scenario`,`op_seq`,`timestamp_ms`,`state`,`action`,`screen`（操作帧另含 `screen_before`）,`result` | 每个场景一个文件，画面·操作·结果按序对齐 |
| 试玩评审 | `evidence/playtest_reviews.json` | `review_id`,`tester`,`version`,`scenario`,`reference_frame{op_seq,timestamp_ms,action}`,`rating`,`comment`,`issues[]`,`bug_repros[]` | 6 条合成测试玩家评审 |
| 版本场景映射 | `evidence/version_scenario_map.json` | `version`,`scenarios[]{name,trajectory_file,review_ids}`,`counts` | 版本 ↔ 场景 ↔ 轨迹 ↔ 评审关联 |
| 运行汇总 | `evidence/run_summary.json` | `starts`,`errors`,`error_rate`,`frame_interval_p95_ms`,`total_frames`,`total_moves`,`outcomes`,`counts` | 真实运行指标 |
| 来源授权 | `ASSETS_LICENSE.md` | 表列：素材文件、作者、来源、许可证、允许训练、允许改写 | 逐项覆盖全部素材/源码/证据 |

## 5. 关联规则（三要素对齐）

- 轨迹每帧固定四元组 `version + scenario + op_seq + timestamp_ms`；`op_seq` 从 0 连续递增，`timestamp_ms = op_seq × frame_interval_ms`（headless 确定性虚拟时钟）。
- 操作帧（`action.type == "swap"`）同时记录 `screen_before`（交换前画面）、`screen`（消除并补块后的画面）、`result`（`cleared`/`score_delta`/`score_total`/`cascades`/`steps`）；相邻操作帧满足 `frame[k].screen_before == frame[k-1].screen`。
- 评审记录用 `version + scenario + reference_frame.op_seq` 定位到唯一轨迹帧；`bug_repros[]` 同样携带 `version`/`scenario`/`op_seq`/`steps`/`expected`/`actual`。
- `outcome` 与计分口径：`win ⇔ score >= target_score`；P95 取升序第 95 百分位（nearest-rank）；错误率 = `errors / starts`。

## 6. 可供量

- 可运行游戏工程：1 套
- 关卡场景：3 个
- 试玩评审：6 条
- 同类可供量：1 套（本单交付；同一生成器可继续扩展新关卡，单套 1 个工程 3 场景 6 评审）

以上数量与 `assets/levels.json`、`evidence/trajectory_*.json`、`evidence/playtest_reviews.json` 实际计数一一对应（由 `test_available_quantity_matches_actual_counts` 断言）。

## 7. 环境变量配置与回滚

所有可调参数集中在 `src/config.py`，进程启动时读取环境变量；修改后重跑 `main.py` 即生效，无需改代码。

| 参数 | 环境变量 | 默认值（回滚值） | 生效方式 | 说明 |
|---|---|---|---|---|
| 棋盘尺寸 | `B3_BOARD_SIZE` | `8` | 下次进程启动 | 必须 >= 3，正方形棋盘 |
| 方块颜色数 | `B3_COLOR_COUNT` | `5` | 下次进程启动 | 必须 >= 3 |
| 基础随机种子 | `B3_BASE_SEED` | `20261227` | 下次进程启动 | 与关卡 `seed_offset` 相加 |
| 轨迹帧间隔(ms) | `B3_FRAME_INTERVAL_MS` | `100` | 下次进程启动 | 虚拟时间戳步长，必须 >= 1 |
| 证据输出目录 | `B3_EVIDENCE_DIR` | `evidence` | 下次进程启动 | 相对项目根；CLI `--evidence-out` 优先 |

**回滚方法**：`unset B3_BOARD_SIZE`（或设为表中默认值 `8`）后重跑；`assets/levels.json` 改动用 `git checkout -- assets/levels.json` 回滚。
**无硬编码证明**：`src.tests.test_core::test_board_dimensions_are_config_driven_not_hardcoded` 用 AST 扫描 9 个逻辑模块，整数常量 `8` 出现次数为 0；并验证 `B3_BOARD_SIZE=6` 时全部轨迹帧画面为 6×6。

## 8. 验证与复现

```bash
cd casual-game-b3
python3 -m pytest -q
python3 main.py --headless --scenario all --evidence-out /tmp/b3-evidence
```

真实运行输出见 `docs/orders/16647.md`（含环境版本、pytest 原始输出、运行指标与证据文件清单）。

## 9. 验收标准逐条对应

| 验收标准 | 实现 / 交付文件 | 自动化测试 |
|---|---|---|
| 1. 交付一套「休闲小品·可运行游戏工程」材料并附结构/格式说明 | `README.md`、`DESIGN_DRAFT.md`、`src/`、`assets/`、`CHANGELOG.md`、`evidence/`、`ASSETS_LICENSE.md` | `src.tests.test_acceptance::test_project_layout_and_format_docs_complete`、`src.tests.test_acceptance::test_design_draft_covers_game_and_evidence_formats` |
| 2. 工程能运行 / 轨迹三要素可对齐 / 评审可定位到版本场景 | `src/main.py`、`src/game_scene.py`、`src/board_controller.py`、`src/match_resolver.py`、`src/input_recorder.py`、`src/playtest_review.py`、`evidence/` | `src.tests.test_acceptance::test_game_runs_headless_all_scenarios_exit_code_and_outputs`、`src.tests.test_acceptance::test_game_scene_state_machine_transitions`、`src.tests.test_acceptance::test_trajectory_three_elements_aligned`、`src.tests.test_acceptance::test_review_locates_version_scenario_and_frame`、`src.tests.test_acceptance::test_playtest_reviews_include_evaluation_issues_and_bug_repros` |
| 3. 写明可供量 | `README.md` §6、`evidence/version_scenario_map.json`、`evidence/run_summary.json` | `src.tests.test_acceptance::test_available_quantity_matches_actual_counts`、`src.tests.test_acceptance::test_version_scenario_map_covers_all_scenarios_and_reviews` |
| 4. 附来源与授权说明 | `ASSETS_LICENSE.md`、`LICENSE`、`CHANGELOG.md` | `src.tests.test_acceptance::test_assets_license_complete_and_permits_training_rewrite`、`src.tests.test_acceptance::test_no_real_user_data_or_secrets_in_deliverables`、`src.tests.test_acceptance::test_version_changelog_links_scenarios_and_matches_evidence` |
