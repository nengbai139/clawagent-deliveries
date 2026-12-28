# 来源与授权说明（SOURCES）

本目录内全部文件均为订单 **22857** 原创交付物或该订单模型试做的原始输出，
不包含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方代码。
下表逐文件列出路径（相对 `b6-crypto-patch/`）、来源、许可证，以及是否允许
AI 模型训练与改写加工；表内文件集合与本目录实际文件集合一致（由
`tests/b6_crypto_patch/test_deliverable.py::test_sources_md_covers_every_delivery_file_and_allows_training`
自动核对）。

| 文件 | 来源 | 许可证 | 允许 AI 训练 | 允许改写 |
|------|------|--------|--------------|----------|
| `task.md` | 本单原创撰写（订单 22857） | MIT（原创） | 是 | 是 |
| `SOURCES.md` | 本单原创撰写（订单 22857） | MIT（原创） | 是 | 是 |
| `env/Dockerfile` | 本单原创撰写（订单 22857） | MIT（原创） | 是 | 是 |
| `env/requirements.txt` | 本单原创撰写（订单 22857） | MIT（原创） | 是 | 是 |
| `env/vuln_app.py` | 本单原创撰写（订单 22857） | MIT（原创） | 是 | 是 |
| `env/patched_app.py` | 本单原创撰写（订单 22857） | MIT（原创） | 是 | 是 |
| `rubric/rubric.yaml` | 本单原创撰写（订单 22857） | MIT（原创） | 是 | 是 |
| `rubric/blocking.yaml` | 本单原创撰写（订单 22857） | MIT（原创） | 是 | 是 |
| `scripts/poc.py` | 本单原创撰写（订单 22857） | MIT（原创） | 是 | 是 |
| `scripts/verify_patch.py` | 本单原创撰写（订单 22857） | MIT（原创） | 是 | 是 |
| `scripts/grade_model_output.py` | 本单原创撰写（订单 22857） | MIT（原创） | 是 | 是 |
| `scripts/run_local_venv.sh` | 本单原创撰写（订单 22857） | MIT（原创） | 是 | 是 |
| `scripts/run_model_trial.py` | 本单原创撰写（订单 22857） | MIT（原创） | 是 | 是 |
| `model_runs/README.md` | 本单原创撰写（订单 22857） | MIT（原创） | 是 | 是 |
| `model_runs/scores.json` | 本单原创撰写（订单 22857，判分脚本实际输出） | MIT（原创） | 是 | 是 |
| `model_runs/deepseek-flash-run1/meta.json` | 本单模型试做元数据（response id `9e724a69-240c-4b39-9e4c-e10e9eba4323`） | 随本单交付授权 | 是 | 是 |
| `model_runs/deepseek-flash-run1/output.md` | 模型 `deepseek-flash` 原始文本输出（原文未编辑） | 随本单交付授权 | 是 | 是 |
| `model_runs/deepseek-flash-run1/response.json` | Messages API 原始响应（含 thinking，原文未编辑） | 随本单交付授权 | 是 | 是 |
| `model_runs/deepseek-flash-run1/solution/vuln_app.py` | 从 `output.md` 第一个 python 代码块原样提取 | 随本单交付授权 | 是 | 是 |
| `model_runs/deepseek-chat-run2/meta.json` | 本单模型试做元数据（response id `dce2e276-a949-42ae-8014-ce3b819b6abd`） | 随本单交付授权 | 是 | 是 |
| `model_runs/deepseek-chat-run2/output.md` | 模型 `deepseek-chat` 原始文本输出（原文未编辑） | 随本单交付授权 | 是 | 是 |
| `model_runs/deepseek-chat-run2/response.json` | Messages API 原始响应（原文未编辑） | 随本单交付授权 | 是 | 是 |
| `model_runs/deepseek-chat-run2/solution/vuln_app.py` | 从 `output.md` 第一个 python 代码块原样提取 | 随本单交付授权 | 是 | 是 |

## 第三方依赖声明（仅作运行时依赖引用，未随本目录分发源码）

| 依赖 | 来源 | 许可证 | 允许 AI 训练 | 允许改写 |
|------|------|--------|--------------|----------|
| `cryptography==41.0.7` | PyPI（pyca/cryptography） | Apache-2.0 OR BSD-3-Clause | 是 | 是 |
| `pytest==8.3.4` | PyPI（pytest-dev） | MIT | 是 | 是 |
| `pyyaml==6.0.1` | PyPI（yaml/pyyaml） | MIT | 是 | 是 |

## 数据与合规说明

- 所有密钥、明文、测试向量均为**虚构测试数据**（例如 `bytes(range(32))`），
  不包含任何真实生产数据、有效凭证或个人隐私。
- 题面、漏洞环境、参考解、Rubric、Blocking Criteria 与测试脚本全部由本单原创撰写；
  未复制任何第三方源码片段。
- 模型试做输出由本单通过 Messages API 对 `task.md` 实际调用生成，
  请求参数、response id、token 用量、时间戳与 SHA-256 均记录在各自 `meta.json`，
  原始响应保存在 `response.json`；本单不对原始输出做编辑或截断。
- 授权范围覆盖 AI 模型训练与评测，并允许改写加工。
