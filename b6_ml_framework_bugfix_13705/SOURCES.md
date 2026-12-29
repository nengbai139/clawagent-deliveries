# 来源、许可证与合规说明（任务 13705）

## 1. 总声明

- 本任务包（`b6_ml_framework_bugfix_13705/`）内**全部文件均为本订单自写原创内容**，
  不包含第三方开源代码、教程片段、数据集或模型权重；
- **无真实生产数据、无有效凭证、无个人隐私**；测试数据全部为虚构数值，由
  `numpy.random.default_rng(<固定种子>)` 或常量数组在测试运行时生成（种子：`20261229`、`7`、`0`）；
- 许可证：**MIT**（全文见 `LICENSE.md`），覆盖 **AI 模型训练、评测、改写加工** 与再分发；
- 未使用 PyTorch 或任何外部 ML 服务（`environment/requirements.txt` 仅含 numpy/pytest/pytest-cov/coverage/PyYAML/ruff）。

## 2. 逐文件来源与许可证

| 文件（相对 `b6_ml_framework_bugfix_13705/`） | 来源 | 许可证 | 说明 |
| --- | --- | --- | --- |
| `TASK.md` | 自写原创 | MIT | 任务说明、行为契约、修改约束、复现命令 |
| `SOURCES.md` | 自写原创 | MIT | 本文件：逐文件来源/许可清单 |
| `LICENSE.md` | 自写原创（MIT 标准文本） | MIT | 授权覆盖训练/评测/改写加工 |
| `pytest.ini` | 自写原创 | MIT | 任务包内 pytest 配置 |
| `environment/Dockerfile` | 自写原创 | MIT | `python:3.11-slim` 基础镜像说明与依赖安装 |
| `environment/requirements.txt` | 自写原创 | MIT | 依赖版本锁定（实测版本见文件注释） |
| `environment/init.sh` | 自写原创 | MIT | 环境自检脚本 |
| `environment/src/__init__.py` | 自写原创 | MIT | 含 Bug 起始源码（包导出） |
| `environment/src/tensor.py` | 自写原创 | MIT | 含 Bug 起始源码（不参与修复的张量实现） |
| `environment/src/autograd.py` | 自写原创 | MIT | 含 Bug 起始源码（`matmul_backward`、`relu_backward` 缺陷） |
| `environment/src/optimizer.py` | 自写原创 | MIT | 含 Bug 起始源码（`SGD.step`、`lr_schedule` 缺陷） |
| `reference_solution/src/__init__.py` | 自写原创 | MIT | 与 `environment/src/__init__.py` 逐字节一致 |
| `reference_solution/src/tensor.py` | 自写原创 | MIT | 与 `environment/src/tensor.py` 逐字节一致 |
| `reference_solution/src/autograd.py` | 自写原创 | MIT | 参考解：修复 `matmul_backward`、`relu_backward` |
| `reference_solution/src/optimizer.py` | 自写原创 | MIT | 参考解：修复 `lr_schedule`、`SGD.step` |
| `rubric/rubric.yaml` | 自写原创 | MIT | 4 维 20 条确定性评分细则（每条 5 分） |
| `rubric/blocking_criteria.yaml` | 自写原创 | MIT | 5 条 Blocking Criteria |
| `rubric/run.py` | 自写原创 | MIT | 自动判分器（测试/覆盖率/diff/ruff/AST） |
| `test/conftest.py` | 自写原创 | MIT | 测试夹具：`TENSORGRAPH_SRC_DIR` 解析与临时叠加 |
| `test/test_autograd.py` | 自写原创 | MIT | 反向算子数值正确性测试（固定种子 `20261229`、`7`） |
| `test/test_optimizer.py` | 自写原创 | MIT | 学习率调度与 SGD 步进测试（固定种子 `0`） |
| `test/test_coverage.py` | 自写原创 | MIT | 行覆盖率 >= 85% 闸门测试 |
| `model_attempts/deepseek-chat_report.md` | 自写报告 + 真实 API 输出 | MIT | 模型试做报告（输入提示、完整输出代码、Rubric 判分） |
| `model_attempts/deepseek-reasoner_report.md` | 自写报告 + 真实 API 输出 | MIT | 模型试做报告（输入提示、完整输出代码、Rubric 判分） |
| `model_attempts/deepseek-chat_grade.json` | 自写原创（`run.py` 实际输出） | MIT | deepseek-chat 候选的判分 JSON |
| `model_attempts/deepseek-reasoner_grade.json` | 自写原创（`run.py` 实际输出） | MIT | deepseek-reasoner 候选的判分 JSON |
| `model_attempts/raw/deepseek-chat_prompt.txt` | 自写原创 | MIT | 发给模型的输入提示全文 |
| `model_attempts/raw/deepseek-chat_response.json` | 模型 API 真实响应 | MIT（受本任务包许可约束） | 2026-12-29 `deepseek-chat` 接口原始响应 |
| `model_attempts/raw/deepseek-reasoner_prompt.txt` | 自写原创 | MIT | 发给模型的输入提示全文 |
| `model_attempts/raw/deepseek-reasoner_response.json` | 模型 API 真实响应 | MIT（受本任务包许可约束） | 2026-12-29 `deepseek-reasoner` 接口原始响应 |
| `model_attempts/candidates/deepseek-chat/__init__.py` | 自写原创（同 `environment/src`） | MIT | 候选目录中的未改动文件 |
| `model_attempts/candidates/deepseek-chat/tensor.py` | 自写原创（同 `environment/src`） | MIT | 候选目录中的未改动文件 |
| `model_attempts/candidates/deepseek-chat/autograd.py` | 模型输出（`deepseek-chat`） | MIT（受本任务包许可约束） | 模型修复后的 `autograd.py` |
| `model_attempts/candidates/deepseek-chat/optimizer.py` | 模型输出（`deepseek-chat`） | MIT（受本任务包许可约束） | 模型修复后的 `optimizer.py` |
| `model_attempts/candidates/deepseek-reasoner/__init__.py` | 自写原创（同 `environment/src`） | MIT | 候选目录中的未改动文件 |
| `model_attempts/candidates/deepseek-reasoner/tensor.py` | 自写原创（同 `environment/src`） | MIT | 候选目录中的未改动文件 |
| `model_attempts/candidates/deepseek-reasoner/autograd.py` | 模型输出（`deepseek-reasoner`） | MIT（受本任务包许可约束） | 模型修复后的 `autograd.py` |
| `model_attempts/candidates/deepseek-reasoner/optimizer.py` | 模型输出（`deepseek-reasoner`） | MIT（受本任务包许可约束） | 模型修复后的 `optimizer.py` |

## 3. 模型试做与外部服务合规

- 试做通过 Anthropic 兼容接口 `POST /v1/messages` 调用通用文本模型（`deepseek-chat`、`deepseek-reasoner`），
  输入仅包含本任务自写的题目契约与含 Bug 源码，**不含任何真实用户数据、生产数据或凭证**；
- 模型输出仅用于本任务包的 `model_attempts/`，已按 MIT 许可随任务包分发；
- 试做环境未提供服务商的 OpenAI GPT-4o / Anthropic Claude 凭据，因此投标承诺中的
  `gpt-4o_report.md` / `claude_report.md` 以两项可实际调用的主流强模型试做替代，
  偏差已在 `docs/orders/22718.md` 中说明。

## 4. 许可覆盖范围对照

| 要求 | 本任务包状态 |
| --- | --- |
| 允许 AI 模型训练 | 是（MIT，见 `LICENSE.md` 授权范围说明第 2 条） |
| 允许评测 / 基准测试 | 是（同上第 2 条） |
| 允许改写加工 | 是（同上第 1 条） |
| 来源可追溯 | 是（本文件 §2 逐文件列出；模型试做保留 prompt 与原始响应） |
| 无第三方无权内容 | 是（全部自写；无第三方代码/数据/权重） |
