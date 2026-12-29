# B3 多人联机·游玩轨迹·专家 #07700

本交付包提供一套**多人联机**（4 名玩家 / 虚拟 ClientId）**游玩轨迹**专家级素材：
可运行工程源码、三要素轨迹（帧/输入/结果）、试玩评审与 Bug 复现、结构说明、来源与授权说明。
全部数据由固定随机种子（`seed=7700`）虚构生成，可重复、可逐项核对。

## 技术栈与环境

- 运行时：Python 3.10+（实测 Python 3.12.3），仅使用标准库（`csv` / `json` / `multiprocessing`）；
- 测试：pytest >= 8.0（实测 9.2.0；按下方快速开始安装到当前 Python 环境）；
- 工程源码：Unity 2021.3 LTS + Netcode for GameObjects 1.2.0（C# 源码见 `project/UnityProject/`）；
- 无外部账号、无数据库、无网络依赖；无 pandas 硬依赖（轨迹读写用标准库 `csv`）。

## 快速开始

在仓库根目录执行（评审可照此复核）：

```bash
# 1. 重新生成全部轨迹（默认写回 b3_mp_trajectory_07700/trajectory/）
cd b3_mp_trajectory_07700
python3 project/simulator.py
# 期望：SIM_OK matches=10 players_per_match=4 scenes=3 frames=18000 inputs=360 version=v1.0.0 seed=7700

# 2. 校验三要素对齐与版本可查
python3 trajectory/align_check.py
# 期望：ALIGN_OK max_error_ms=4 tolerance_ms=5 frames=18000 inputs=360 matches=10

# 3. 跑自动化测试（回到仓库根目录）
cd ..
python3 -m pytest --noconftest -v tests/b3_trajectory
```

> 说明：仓库根 `tests/conftest.py` 属于同仓库既有的 IAM 示例（依赖 fastapi/fakeredis 等）；本交付的 b3 测试自包含、不使用任何夹具，因此加 `--noconftest` 后只需 pytest 即可运行。

Unity 工程 Play Mode 启动步骤见 `project/README.md`（需本地安装 Unity 2021.3 LTS + Netcode 1.2.0；
无 Unity 环境时使用上面的 `project/simulator.py` 本地多进程兜底，日志格式完全一致）。

## 参数/配置载体

所有可调参数只在 `meta/seed.json` 声明，并可用环境变量覆盖（无需改代码）：

| 参数 | 环境变量 | 默认值（`meta/seed.json`） | 说明 |
| --- | --- | --- | --- |
| `seed` | `B3_SEED` | `7700` | 随机种子，决定 10 局全部帧/输入/得分 |
| `matches` | `B3_MATCHES` | `10` | 对局数 |
| `players` | `B3_PLAYERS` | `4` | 每局玩家/虚拟 Client 数 |
| `frames_per_scene` | `B3_FRAMES_PER_SCENE` | `150` | 每幕帧数 |
| `frame_interval_ms` | `B3_FRAME_INTERVAL_MS` | `20` | 帧间隔（毫秒） |
| `input_events_per_scene` | `B3_INPUT_EVENTS_PER_SCENE` | `3` | 每玩家每幕输入事件数 |
| `input_jitter_max_ms` | `B3_INPUT_JITTER_MAX_MS` | `4` | 输入相对帧时间戳最大抖动（毫秒） |
| `align_tolerance_ms` | `B3_ALIGN_TOLERANCE_MS` | `5` | 对齐误差阈值（毫秒） |
| `version` | `B3_VERSION` | `v1.0.0` | 写入 `result_log.json` 的版本号 |

- 生效方式：每次运行 `project/simulator.py` / `trajectory/align_check.py` 时读取，**无需常驻服务或重启**；
- 回滚方式：取消对应环境变量，或把 `meta/seed.json` 恢复为仓库当前版本（`git checkout -- b3_mp_trajectory_07700/meta/seed.json`）；
- 无硬编码：默认值全部在 `meta/seed.json`，代码中的默认值仅指向配置文件路径（见 `project/sim/config.py`）。

## 可供量

| 指标 | 数值 | 统计口径 |
| --- | --- | --- |
| 对局 | 10 局 | `trajectory/result_log.json` 的 `results` 条目数 |
| 场景 | 3 幕 | `lobby` / `room` / `match`（见 `meta/scene_map.md`） |
| 帧记录 | 18000 行 | `trajectory/frame_log.csv` 数据行（不含表头；10 局×3 幕×150 帧×4 玩家） |
| 输入事件 | 360 条 | `trajectory/input_log.csv` 数据行（不含表头；10 局×3 幕×3 事件×4 玩家） |
| 评审问题 | 6 条 | `review/playtest_report.md` 3 条（PT-01~03）+ `review/bug_repro.md` 3 条（BUG-001~003） |

## 目录结构

```text
b3_mp_trajectory_07700/
├── README.md
├── STRUCTURE.md
├── SOURCES.md
├── LICENSE.md
├── requirements.txt
├── project/                  # 可运行工程（Unity 源码 + 多进程模拟器兜底）
├── trajectory/               # frame_log.csv（画面层：逐帧坐标/动画状态）/ input_log.csv（操作层）/ result_log.json（结果层）/ align_check.py
├── review/                   # playtest_report.md / bug_repro.md
└── meta/                     # version_history.md / scene_map.md / seed.json
```

详细格式、字段定义与对齐规则见 `STRUCTURE.md`；逐文件来源与授权见 `SOURCES.md` 与 `LICENSE.md`。

## 验收标准逐条对应

| 验收标准 | 实现/载体 | 自动化测试 |
| --- | --- | --- |
| 1. 交付一套「多人联机·游玩轨迹」材料并附结构/格式说明 | `project/`、`trajectory/`、`review/`、`meta/`、`STRUCTURE.md` | `test_package_contains_required_artifacts_and_structure_doc`、`test_structure_doc_fields_match_actual_log_headers`、`test_unity_project_scripts_define_required_behaviors` |
| 2. 工程能运行 / 轨迹三要素可对齐 / 评审可定位到版本场景 | `project/simulator.py`、`trajectory/align_check.py`、`review/` 双键锚定 | `test_simulator_runs_end_to_end_and_is_deterministic`、`test_config_env_override_works_and_tunables_live_in_seed_json`、`test_align_check_passes_on_committed_trajectory`、`test_align_check_detects_misalignment_over_tolerance`、`test_align_check_reports_missing_version`、`test_result_log_consistency_and_version_anchor`、`test_review_entries_locate_to_version_and_scene` |
| 3. 写明可供量 | 本文件「可供量」与 `STRUCTURE.md`「可供量」 | `test_available_quantity_matches_actual_trajectory_and_review` |
| 4. 附来源与授权说明 | `SOURCES.md`、`LICENSE.md` | `test_sources_covers_every_deliverable_file`、`test_license_allows_ai_training_eval_and_rewrite` |

## 来源与合规

- 全部文件来源与许可证逐项列于 `SOURCES.md`；授权条款见 `LICENSE.md`（MIT + 明确允许 AI 模型训练、评测与改写加工）。
- 数据全部虚构（`meta/seed.json` 的 `seed=7700` 生成），不含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容。
