# 来源与授权说明（订单 22619）

## 总则

- **素材来源**：本单全部题目代码、测试、参考解、Rubric、判分器与扰动夹具均为 **2026-12-23 从零编写的虚构内容**（订单 22619），不依赖、不复制任何第三方仓库或商业素材。
- **授权范围**：代码/测试/脚本采用 **Apache-2.0**，文档/Rubric/任务文本采用 **CC-BY-4.0**；两者均允许 **AI 模型训练、评测、改写加工与再分发**。
- **合规声明**：**无真实生产数据**、无有效凭证（API key/token/密码）、无个人隐私；所有测试数据由 fixture/内存对象生成，评审无需外部账号、数据库或密钥。
- **模型试做**：`eval/deepseek_trial_response.json` / `eval/deepseek_output.txt` 是 2026-12-23 通过 DeepSeek 公开 API（`deepseek-chat`）得到的原始输出，未经人工改写或删减；仅作为评测记录保存，不构成第三方代码交付。
- **可追溯性**：模型原始响应的 SHA-256 为 `122b2b13b0911e5e295233dca7d8919c529547d428d5ee86dfd84b4ea9a2eac1`，见 `eval/deepseek_trial_meta.json`；请求 prompt 见 `eval/deepseek_prompt.txt`。

## 逐文件清单（覆盖 `task/` 下全部交付文件）

| 文件 | 组件 | 版本 | 来源 | 许可证 | 授权范围 |
|---|---|---|---|---|---|
| `code/__init__.py` | 解释器题目代码（虚构） | 1.0 | 本单从零编写，无第三方代码 | Apache-2.0 | AI 训练/评测/改写/再分发 |
| `code/jit_cacheir.py` | 解释器题目代码（虚构） | 1.0 | 本单从零编写，无第三方代码 | Apache-2.0 | AI 训练/评测/改写/再分发 |
| `eval/deepseek_candidate/code/__init__.py` | 模型试做候选包初始化文件 | 1.0 | 复制自题目 starter code/__init__.py | Apache-2.0 | AI 训练/评测/改写/再分发 |
| `eval/deepseek_candidate/code/jit_cacheir.py` | 主流强模型试做原始输出及落盘候选 | 1.0（2026-12-23T03:26:33Z 调用） | 由 DeepSeek 公开 API（deepseek-chat）生成，未人工改写或删减 | 模型输出受 DeepSeek 服务条款约束；仅作评测记录 | AI 评测记录保存与复核；不含第三方代码/凭证/隐私 |
| `eval/deepseek_candidate/tests_candidate/test_bounds_regression.py` | 主流强模型试做原始输出及落盘候选 | 1.0（2026-12-23T03:26:33Z 调用） | 由 DeepSeek 公开 API（deepseek-chat）生成，未人工改写或删减 | 模型输出受 DeepSeek 服务条款约束；仅作评测记录 | AI 评测记录保存与复核；不含第三方代码/凭证/隐私 |
| `eval/deepseek_output.txt` | 主流强模型试做原始输出及落盘候选 | 1.0（2026-12-23T03:26:33Z 调用） | 由 DeepSeek 公开 API（deepseek-chat）生成，未人工改写或删减 | 模型输出受 DeepSeek 服务条款约束；仅作评测记录 | AI 评测记录保存与复核；不含第三方代码/凭证/隐私 |
| `eval/deepseek_prompt.txt` | 模型试做 prompt / 元数据 / 报告 / 判分 | 1.0 | 本单从零编写或由 rubric.py 实测生成 | CC-BY-4.0 / Apache-2.0 | AI 训练/评测/改写/再分发 |
| `eval/deepseek_score.json` | 模型试做 prompt / 元数据 / 报告 / 判分 | 1.0 | 本单从零编写或由 rubric.py 实测生成 | CC-BY-4.0 / Apache-2.0 | AI 训练/评测/改写/再分发 |
| `eval/deepseek_trial.md` | 模型试做 prompt / 元数据 / 报告 / 判分 | 1.0 | 本单从零编写或由 rubric.py 实测生成 | CC-BY-4.0 / Apache-2.0 | AI 训练/评测/改写/再分发 |
| `eval/deepseek_trial_meta.json` | 模型试做 prompt / 元数据 / 报告 / 判分 | 1.0 | 本单从零编写或由 rubric.py 实测生成 | CC-BY-4.0 / Apache-2.0 | AI 训练/评测/改写/再分发 |
| `eval/deepseek_trial_response.json` | 主流强模型试做原始输出及落盘候选 | 1.0（2026-12-23T03:26:33Z 调用） | 由 DeepSeek 公开 API（deepseek-chat）生成，未人工改写或删减 | 模型输出受 DeepSeek 服务条款约束；仅作评测记录 | AI 评测记录保存与复核；不含第三方代码/凭证/隐私 |
| `eval/partial_fix_candidate/code/__init__.py` | 扰动解 / 半补丁候选夹具 | 1.0 | 复制自 solution/ 下对应文件 | Apache-2.0 | AI 训练/评测/改写/再分发 |
| `eval/partial_fix_candidate/code/jit_cacheir.py` | 扰动解 / 半补丁候选夹具 | 1.0 | 复制自 solution/ 下对应文件 | Apache-2.0 | AI 训练/评测/改写/再分发 |
| `eval/partial_fix_score.json` | 对照解判分报告（JSON） | 1.0 | 由 rubric.py 在本单夹具上实测生成 | Apache-2.0 | AI 训练/评测/改写/再分发 |
| `eval/perturbed_candidate/code/__init__.py` | 扰动解 / 半补丁候选夹具 | 1.0 | 复制自 solution/ 下对应文件 | Apache-2.0 | AI 训练/评测/改写/再分发 |
| `eval/perturbed_candidate/code/jit_cacheir.py` | 扰动解 / 半补丁候选夹具 | 1.0 | 复制自 solution/ 下对应文件 | Apache-2.0 | AI 训练/评测/改写/再分发 |
| `eval/perturbed_score.json` | 对照解判分报告（JSON） | 1.0 | 由 rubric.py 在本单夹具上实测生成 | Apache-2.0 | AI 训练/评测/改写/再分发 |
| `eval/reference_score.json` | 对照解判分报告（JSON） | 1.0 | 由 rubric.py 在本单夹具上实测生成 | Apache-2.0 | AI 训练/评测/改写/再分发 |
| `harbor.yaml` | Harbor 任务清单 | 1.0 | 本单从零编写 | CC-BY-4.0 | AI 训练/评测/改写/再分发 |
| `pytest.ini` | pytest 配置 | 1.0 | 本单从零编写 | Apache-2.0 | AI 训练/评测/改写/再分发 |
| `rubric.md` | Rubric 文本与可执行配置 | 1.0 | 本单从零编写 | CC-BY-4.0 | AI 训练/评测/改写/再分发 |
| `rubric.py` | 可执行判分器 | 1.0 | 本单从零编写 | Apache-2.0 | AI 训练/评测/改写/再分发 |
| `rubric_config.json` | Rubric 文本与可执行配置 | 1.0 | 本单从零编写 | CC-BY-4.0 | AI 训练/评测/改写/再分发 |
| `solution/partial_fix_jit_cacheir.py` | 参考解 / 扰动解 / 半补丁夹具 | 1.0 | 本单从零编写 | Apache-2.0 | AI 训练/评测/改写/再分发 |
| `solution/patch.diff` | 参考解 / 扰动解 / 半补丁夹具 | 1.0 | 本单从零编写 | Apache-2.0 | AI 训练/评测/改写/再分发 |
| `solution/perturbed_jit_cacheir.py` | 参考解 / 扰动解 / 半补丁夹具 | 1.0 | 本单从零编写 | Apache-2.0 | AI 训练/评测/改写/再分发 |
| `sources.md` | 授权清单（本文件） | 1.0 | 本单从零编写 | CC-BY-4.0 | AI 训练/评测/改写/再分发 |
| `tests/__init__.py` | 7 条判分测试（虚构） | 1.0 | 本单从零编写 | Apache-2.0 | AI 训练/评测/改写/再分发 |
| `tests/test_jit_cacheir.py` | 7 条判分测试（虚构） | 1.0 | 本单从零编写 | Apache-2.0 | AI 训练/评测/改写/再分发 |
| `tests_meta/test_acceptance.py` | 交付验收测试 | 1.0 | 本单从零编写 | Apache-2.0 | AI 训练/评测/改写/再分发 |
| `verify_reference.sh` | 参考解应用与验证脚本 | 1.0 | 本单从零编写 | Apache-2.0 | AI 训练/评测/改写/再分发 |

## 仓库交付说明（本单分支新增）

| 文件 | 来源 | 许可证 | 授权范围 |
|---|---|---|---|
| `docs/orders/22619.md` | 本单从零编写（交付说明） | CC-BY-4.0 | AI 训练/评测/改写/再分发 |
| `README.md`（仅新增 #22619 索引行） | 本单修改 | CC-BY-4.0 | AI 训练/评测/改写/再分发 |
