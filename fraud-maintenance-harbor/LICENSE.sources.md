# 来源与授权说明（LICENSE.sources.md）

本任务环境为原创交付物：全部业务场景、代码、测试、种子数据与文档均为本项目原创生成，
交易与用户数据全部为虚构种子数据（`env/seed.py` 固定随机种子生成），不含真实生产数据、
个人隐私、有效凭证或无权对外交付的第三方内容。

## 交付物来源与授权

| 交付物 | 来源 | 许可证 | 允许训练 | 允许改写 |
| --- | --- | --- | --- | --- |
| `solution/scoring_engine.py` | 原创（本项目参考解） | MIT（本项目） | 是 | 是 |
| `solution/__init__.py` | 原创（本项目包标记） | MIT（本项目） | 是 | 是 |
| `env/schema.sql` | 原创（本项目最终表结构） | MIT（本项目） | 是 | 是 |
| `env/seed.py` | 原创（虚构种子数据生成脚本） | MIT（本项目） | 是 | 是 |
| `env/migrate.py` | 原创（SQLite 迁移运行器） | MIT（本项目） | 是 | 是 |
| `env/migrations/` | 原创（001/002 up/down SQL 迁移） | MIT（本项目） | 是 | 是 |
| `task/` | 原创（任务说明、里程碑、依赖图） | MIT（本项目） | 是 | 是 |
| `tests/` | 原创（判分、单测、变异报告、完整性校验） | MIT（本项目） | 是 | 是 |
| `audit/` | 原创（模型试做、反作弊审计及夹具） | MIT（本项目） | 是 | 是 |
| `README.md` | 原创（任务环境说明） | MIT（本项目） | 是 | 是 |
| `pyproject.toml` | 原创（pytest/mutmut 配置） | MIT（本项目） | 是 | 是 |
| `LICENSE.sources.md` | 原创（本授权说明） | MIT（本项目） | 是 | 是 |

## 外部依赖与工具

仅作为运行/测试工具使用，未复制其源码进入交付物；许可证均允许 AI 模型训练与改写。

| 工具/依赖 | 来源 | 许可证 | 允许训练 | 允许改写 |
| --- | --- | --- | --- | --- |
| Python 3.12 标准库（含 sqlite3） | https://www.python.org/ | PSF-2.0 | 是 | 是 |
| SQLite 3.45.1 | https://www.sqlite.org/ | Public Domain | 是 | 是 |
| pytest 9.2.0 | https://pytest.org/ | MIT | 是 | 是 |
| mutmut 3.10.0 | https://github.com/boxed/mutmut | BSD-3-Clause | 是 | 是 |

## 合规声明

- 素材、代码、成品来源可追溯：全部原创，外部工具版本与许可证如上表。
- 无真实生产数据、无个人隐私（用户名为 `user_0001` 形式虚构标识）、无有效凭证。
- 全部内容授权覆盖 AI 模型训练与评测，并允许改写加工；无禁止训练或改写项。
