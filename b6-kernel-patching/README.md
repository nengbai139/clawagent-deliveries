# B6 Security Patching · 操作系统内核 · 专家级题目包

一道完整、可复现的 Linux 6.6 LTS 内核安全修补题：修复 `src/vuln_mod.c`
中 `vuln_map_lookup_elem()` 缺失上界检查导致的越界读。
全部数据与代码为虚构教学素材，可安全在一次性 QEMU 客户机中运行。

## 技术栈

| 项 | 版本/说明 |
|---|---|
| 编程语言 | C（内核模块 + 用户态 PoC）、Bash、Python 3.11+ |
| 内核 | Linux 6.6 LTS（`KERNEL_SRC=/usr/src/linux-6.6`） |
| 编译工具 | LLVM/Clang 16（`build.sh` 强制校验）、GCC（用户态 PoC） |
| 运行环境 | QEMU `qemu-system-x86_64`、BusyBox initramfs |
| 容器 | `ubuntu:22.04`（`env/Dockerfile`） |
| 判分 | `rubric/rubric.yaml` + `rubric/score.py`（PyYAML） |
| 外部依赖 | 无数据库、无 SSO、无私有仓库、无凭证 |

## 快速开始

```bash
# 1) 构建镜像（固定 Clang 16 与 Linux 6.6.30 源码）
docker build -t b6-kernel-patching -f env/Dockerfile .

# 2) 在容器内（或已配好同版本依赖的 x86_64 主机）执行
cd b6-kernel-patching
bash env/build.sh                                  # 校验工具链并编译模块/PoC
bash env/launch_qemu.sh                            # 校验 x86_64/内存≥8G/磁盘≥12G 并启动 QEMU
bash tests/verify_fix.sh                           # 客户机内 5 次 PoC + 合法 index 冒烟

# 3) 应用参考补丁后再验证
cp -a . /tmp/b6-patched && cd /tmp/b6-patched
patch -p1 < patch/reference_fix.patch
bash env/build.sh && bash env/launch_qemu.sh
```

修补前（漏洞模块）`exploit_poc oob 20` 返回退出码 2 并打印
`VULNERABLE: ... out-of-range lookup returned value=...`；应用
`patch/reference_fix.patch` 后 `tests/verify_fix.sh` 输出：

```text
PATCH VERIFIED: PoC blocked with -EINVAL (runs=5, pass=5, median_ms=<N>)
```

离线复跑 Rubric 判分（无需 QEMU）：

```bash
python3 rubric/score.py --output evaluation/score_report.yaml
```

## 文件索引（Harbor 映射）

| 类别 | 路径 | 内容 |
|---|---|---|
| 任务说明 | `task/task_spec.md` | 任务、环境、参考解、判分口径、交付契约、Harbor 映射 |
| 环境镜像 | `env/Dockerfile` | `ubuntu:22.04` + Clang 16 + Linux 6.6.30 + QEMU |
| 构建脚本 | `env/build.sh` | 校验架构/Clang 16/内核 6.6，编译 `vuln_mod.ko` 与 `exploit_poc` |
| 启动脚本 | `env/launch_qemu.sh` | 校验 x86_64、内存 ≥8GB、磁盘 ≥12GB，构造 initramfs 启动 QEMU |
| 漏洞源码 | `src/vuln_mod.c`、`src/Makefile` | 缺少 `index >= max_entries` 检查的数组 map 查找模块 |
| 参考补丁 | `patch/reference_fix.patch` | 3 行最小修复：越界返回 `-EINVAL` |
| PoC | `tests/exploit_poc.c` | 用户态越界读 PoC（退出码 0=已阻断 EINVAL，2=越界成功） |
| 验证脚本 | `tests/verify_fix.sh` | 加载模块后跑 PoC 5 次取中位数 + 合法 index 冒烟 |
| Rubric | `rubric/rubric.yaml`、`rubric/score.py` | 4 维度 14 条判分标准，确定性离线打分 |
| Blocking | `rubric/blocking_criteria.md` | 3 条阻断条件，命中任一整题 0 分 |
| 试做记录 | `evaluation/gpt4o_output.md`、`evaluation/claude_output.md` | 主流强模型原始修复输出与验证说明 |
| 试做判分 | `evaluation/gpt4o_scores.yaml`、`evaluation/claude_scores.yaml`、`evaluation/score_report.yaml` | 按 Rubric 同口径逐项得分 |
| 来源授权 | `LICENSE.sources.md` | 逐文件来源、许可证、训练/改写授权 |

## 验收标准逐条对应

| 验收标准 | 对应文件 | 可复核测试 |
|---|---|---|
| 1. 任务、环境、参考解、Rubric、Blocking Criteria 齐全 | `task/`、`env/`、`patch/`、`rubric/`、`src/`、`tests/` | `tests/kernel/test_b6_kernel_patching.py` 的 `test_required_artifact_classes_present`、`test_readme_index_covers_required_classes`、`test_reference_patch_applies_cleanly` |
| 2. Rubric 准确可执行，覆盖代码质量/测试质量/修改范围/代码规范 | `rubric/rubric.yaml`、`rubric/score.py`、`rubric/blocking_criteria.md` | `test_rubric_has_four_weighted_dimensions`、`test_rubric_score_functions_exist`、`test_scorer_reproduces_committed_scores`、`test_scorer_flags_blocking_criteria`、`test_scorer_rejects_off_by_one_guard` |
| 3. 附至少一个主流强模型试做结果（输出与判分） | `evaluation/gpt4o_output.md`、`evaluation/claude_output.md` 及 `*_scores.yaml` | `test_evaluation_records_model_raw_output_and_diff`、`test_evaluation_scores_match_rubric_and_scorer`、`test_at_least_one_model_passes` |
| 4. 附来源与授权说明 | `LICENSE.sources.md` | `test_license_covers_every_file`、`test_license_allows_training_and_rewriting`、`test_package_contains_no_absolute_build_paths` |
