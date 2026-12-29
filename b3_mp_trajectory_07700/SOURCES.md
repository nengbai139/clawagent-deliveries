# 来源与授权说明（SOURCES）

## 总声明

- 全部文件为本次自写代码或由固定随机种子 `seed=7700`（`meta/seed.json`）生成的虚构测试数据；
- 合规声明：无生产数据、无有效凭证、无个人隐私；不含无权对外交付的第三方内容；
- 不使用需另行付费的第三方素材；无 Unity 内置商业素材随包分发；
- 统一许可证：MIT，并明确允许 AI 模型训练、评测与改写加工（见 `LICENSE.md`）。

## 逐文件来源与许可证

| 文件（仓库相对路径） | 来源 | 许可证 |
| --- | --- | --- |
| `b3_mp_trajectory_07700/README.md` | 自写文档 | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/STRUCTURE.md` | 自写文档 | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/SOURCES.md` | 自写文档 | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/LICENSE.md` | 自写文档 | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/requirements.txt` | 自写依赖清单 | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/__init__.py` | 自写代码 | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/project/README.md` | 自写文档 | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/project/__init__.py` | 自写代码 | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/project/simulator.py` | 自写代码（模拟器 CLI） | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/project/sim/__init__.py` | 自写代码 | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/project/sim/config.py` | 自写代码（配置载体） | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/project/sim/engine.py` | 自写代码（多进程模拟） | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/project/sim/run.py` | 自写代码（命令行入口） | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/project/UnityProject/Assets/Scripts/GameManager.cs` | 自写 Unity C# 源码 | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/project/UnityProject/Assets/Scripts/PlayerController.cs` | 自写 Unity C# 源码 | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/project/UnityProject/Assets/Scripts/ResultLogger.cs` | 自写 Unity C# 源码 | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/trajectory/frame_log.csv` | 虚构种子数据（seed=7700 生成，10 局） | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/trajectory/input_log.csv` | 虚构种子数据（seed=7700 生成，10 局） | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/trajectory/result_log.json` | 虚构种子数据（seed=7700 生成，10 局） | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/trajectory/align_check.py` | 自写代码（对齐校验） | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/review/playtest_report.md` | 自写评审记录（虚构内容） | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/review/bug_repro.md` | 自写 Bug 复现（虚构内容） | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/meta/version_history.md` | 自写元数据 | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/meta/scene_map.md` | 自写元数据 | MIT（允许训练/评测/改写） |
| `b3_mp_trajectory_07700/meta/seed.json` | 自写生成参数（seed=7700） | MIT（允许训练/评测/改写） |
| `tests/b3_trajectory/__init__.py` | 自写测试包 | MIT（允许训练/评测/改写） |
| `tests/b3_trajectory/test_b3_trajectory_delivery.py` | 自写自动化测试 | MIT（允许训练/评测/改写） |
| `docs/orders/16712.md` | 自写订单交付说明 | MIT（允许训练/评测/改写） |

## 覆盖核对

- 覆盖 `b3_mp_trajectory_07700/` 内全部交付文件（含 `project/`、`trajectory/`、`review/`、`meta/`）；
- 自动化核对：`tests/b3_trajectory/test_b3_trajectory_delivery.py::test_sources_covers_every_deliverable_file`。
