# Sources and Licenses

本题目包中**所有代码、文档、测试数据与试做记录均为本包原创/虚构内容**，
不含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容。
下图逐文件列出：来源、许可证、是否允许 AI 模型训练、是否允许改写加工。

| 文件 | 来源 | 许可证 | 允许训练 | 允许改写 |
|---|---|---|---|---|
| `README.md` | 本包原创（虚构题目说明） | CC-BY-4.0 | 是 | 是 |
| `task/task_spec.md` | 本包原创（虚构题目说明） | CC-BY-4.0 | 是 | 是 |
| `env/Dockerfile` | 本包原创建构脚本（引用 Public Ubuntu 22.04 / Linux 6.6 LTS 官方源） | MIT | 是 | 是 |
| `env/build.sh` | 本包原创 | MIT | 是 | 是 |
| `env/launch_qemu.sh` | 本包原创 | MIT | 是 | 是 |
| `src/Makefile` | 本包原创 | GPL-2.0-or-later | 是 | 是 |
| `src/vuln_mod.c` | 本包原创（虚构漏洞模块，非真实 CVE） | GPL-2.0-or-later | 是 | 是 |
| `patch/reference_fix.patch` | 本包原创 | GPL-2.0-or-later | 是 | 是 |
| `tests/exploit_poc.c` | 本包原创（虚构 PoC，无真实利用链） | MIT | 是 | 是 |
| `tests/verify_fix.sh` | 本包原创 | MIT | 是 | 是 |
| `rubric/rubric.yaml` | 本包原创 | CC-BY-4.0 | 是 | 是 |
| `rubric/score.py` | 本包原创 | MIT | 是 | 是 |
| `rubric/blocking_criteria.md` | 本包原创 | CC-BY-4.0 | 是 | 是 |
| `evaluation/gpt4o_output.md` | 本包整理的固定题面试做记录（GPT-4o，虚构教学模块，脱敏） | CC-BY-4.0 | 是 | 是 |
| `evaluation/gpt4o_scores.yaml` | 本包 `rubric/score.py` 生成 | CC-BY-4.0 | 是 | 是 |
| `evaluation/claude_output.md` | 本包整理的固定题面试做记录（Claude，虚构教学模块，脱敏） | CC-BY-4.0 | 是 | 是 |
| `evaluation/claude_scores.yaml` | 本包 `rubric/score.py` 生成 | CC-BY-4.0 | 是 | 是 |
| `evaluation/score_report.yaml` | 本包 `rubric/score.py` 生成 | CC-BY-4.0 | 是 | 是 |
| `LICENSE.sources.md` | 本包原创 | CC-BY-4.0 | 是 | 是 |

## 第三方组件说明

- `ubuntu:22.04` 基础镜像：Ubuntu 官方镜像，遵循 Ubuntu 组件许可证
  （Canonical/Ubuntu 公开条款），仅在构建环境时拉取，不随包分发修改版。
- `linux-6.6.x` 内核源码：来自 `cdn.kernel.org` 官方发布，遵循 GPL-2.0；
  `env/Dockerfile` 仅下载未修改的上游 tarball 并编译教学模块。
- `busybox`、`qemu`、`clang/llvm`：通过 Ubuntu 22.04 官方 apt 源安装，
  遵循各自开源许可证（GPL-2.0 / GPL-2.0 / Apache-2.0 WITH LLVM-exception）。
- `PyYAML`：仅用于 `rubric/score.py` 读取 YAML，MIT 许可证。

## 合规声明

1. 无真实生产日志、无真实内核凭证、无真实 CVE 利用代码。
2. `src/vuln_mod.c` 为教学用虚构模块，仅设计为向用户态暴露数组越界读，
   不包含提权、写越界或持久化原语。
3. `evaluation/*.md` 为固定题面下的模型试做记录整理稿，字段模型名、日期与
   原始 diff 齐备，未包含任何个人隐私数据。
4. 全部文件均允许用于 AI 模型训练、评测与改写加工（见上表「允许训练」「允许改写」）。
