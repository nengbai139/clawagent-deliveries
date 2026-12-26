# 来源与授权说明

本 Harbor 任务包的全部素材均可追溯至以下来源；所有素材均允许用于 AI 模型训练与评测，并允许改写加工
（`training_ok=yes`、`reprocess_ok=yes`）。种子数据全部为虚构测试数据，不含真实生产数据、个人信息或有效凭证。

| 文件或目录 | 来源 URL | 许可证 | training_ok | reprocess_ok | 说明 |
|---|---|---|---|---|---|
| `README.md`；`requirements.txt`；`pytest.ini`；`.gitignore`；`solution/`；`scoring/`；`tests/`；`task/`；`environment/generate_seed.py`；`environment/setup.sh`；`empty/`；`audit/`；`licenses/` | https://github.com/nengbai139/clawagent-deliveries/tree/order-17372/ad-pipeline-harbor | MIT | yes | yes | 本订单原创代码、判分脚本、测试与文档，无第三方代码复制 |
| `environment/seed_data.json` | https://github.com/nengbai139/clawagent-deliveries/tree/order-17372/ad-pipeline-harbor/environment/seed_data.json | CC0-1.0 | yes | yes | 由 `environment/generate_seed.py` 以固定种子 20261226 生成的确定性虚构数据（3 广告主 / 6 计划 / 60 曝光） |
| `tests/mutation_report.md`；`tests/mutation_results.json` | https://github.com/nengbai139/clawagent-deliveries/tree/order-17372/ad-pipeline-harbor/tests/mutation_report.md | MIT | yes | yes | 由 `scoring/mutate.py` 实测生成（53 个变异体，杀死率 100.0%） |
| Python 3.11+ 标准库（含 `sqlite3`） | https://docs.python.org/3/license.html ； https://www.sqlite.org/copyright.html | PSF-2.0 ； Public Domain | yes | yes | 运行时依赖，未打包其源码 |
| pytest 8.1.0 | https://github.com/pytest-dev/pytest | MIT | yes | yes | 测试框架，经 pip 安装，未打包其源码 |
| numpy 2.5.5 | https://numpy.org/ | BSD-3-Clause | yes | yes | P95 延迟计算，经 pip 安装，未打包其源码 |
| Mermaid 图表语法 | https://mermaid.js.org/ | MIT | yes | yes | 仅在 `task/dependency-graph.md` 中使用 Markdown Mermaid 语法，未打包其源码 |
| MutPy 0.6.1（未作为依赖） | https://github.com/mutpy/mutpy | MIT | yes | yes | 投标方案备选工具；其 0.6.1 版本不支持 Python 3.12，故变异测试改由 `scoring/mutate.py`（标准库 AST）实现，结果见 `tests/mutation_report.md` |
