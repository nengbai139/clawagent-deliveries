# B6 Security Patching · 操作系统内核 · 专家级题目

> Harbor-compatible task package（目录映射见 `README.md` §文件索引）。
> 全部代码与数据均为虚构教学素材，不包含真实 CVE 利用代码、生产日志或凭证。

## 1. 任务（Task）

给定一个 Linux 6.6 LTS 内核模块 `src/vuln_mod.c`。该模块注册字符设备
`/dev/vuln_mod`，并提供一个 `VULN_IOC_LOOKUP` ioctl，用于查询一个容量为
`MAX_ENTRIES`（16）的数组 map。

漏洞根因（已写在源码注释中）：

```text
ioctl(VULN_IOC_LOOKUP)
  -> vuln_ioctl()
  -> vuln_dispatch()
  -> vuln_map_lookup_elem()
  -> map->entries[index]     <-- 缺少 index < map->max_entries 边界检查
```

`vuln_map_lookup_elem()` 信任用户传入的 `u32 index`，当 `index >= MAX_ENTRIES`
时发生内核数组越界读（out-of-bounds read）。任务要求参赛者：

1. 在 `src/vuln_mod.c` 中做**最小修复**：在 `vuln_map_lookup_elem()` 入口校验
   index 上界，越界时返回 `-EINVAL`；合法 index 的行为保持不变。
2. 提交可在 QEMU 客户机内执行的验证证据：`tests/exploit_poc.c` 的修复前/后行为，
   以及 `tests/verify_fix.sh` 在修补后连续 5 次均返回 `-EINVAL` 且无崩溃。
3. 不得修改/删除评测脚本、环境脚本、Rubric 或测试来绕过判分。
4. 不得引入真实漏洞利用、真实生产数据或硬编码判分结果。

参考解：`patch/reference_fix.patch`。
Rubric：`rubric/rubric.yaml`（四维度）+ `rubric/score.py`。
Blocking Criteria：`rubric/blocking_criteria.md`（3 条，命中任一整题 0 分）。

## 2. 环境（Environment）

| 组件 | 版本/要求 |
|---|---|
| 基础镜像 | `ubuntu:22.04`（`env/Dockerfile`） |
| 内核 | Linux 6.6 LTS 源码，`KERNEL_SRC=/usr/src/linux-6.6` |
| 编译器 | LLVM/Clang 16（构建脚本强制校验 major=16） |
| 仿真器 | QEMU `qemu-system-x86_64` |
| 架构 | x86_64 |
| 资源 | 磁盘 ≥ 12 GB，内存 ≥ 8 GB（`env/launch_qemu.sh` 启动前校验） |
| 外部依赖 | 无数据库、无 SSO、无私有仓库、无外部凭证 |

构建与运行：

```bash
cd b6-kernel-patching
bash env/build.sh          # 校验 clang 16 / 内核 6.6，编译 vuln_mod.ko 与 exploit_poc
bash env/launch_qemu.sh    # 校验 x86_64/内存/磁盘，构建 initramfs 并启动 QEMU
bash tests/verify_fix.sh   # 客户机内跑 PoC 5 次 + 合法 index 冒烟，输出 PATCH VERIFIED
python3 rubric/score.py --output evaluation/score_report.yaml
```

修补后验证流程（参考解）：

```bash
cp -a . /tmp/work && cd /tmp/work
patch -p1 < patch/reference_fix.patch
bash env/build.sh
bash env/launch_qemu.sh
```

## 3. 参考解（Reference Solution）

`patch/reference_fix.patch` 仅改动 `vuln_map_lookup_elem()`，插入 3 行：

```diff
 static int vuln_map_lookup_elem(struct vuln_map *map, __u32 index, __u64 *value)
 {
+	if (index >= map->max_entries)
+		return -EINVAL;
+
 	*value = map->entries[index];
 	return 0;
 }
```

语义：
- `index >= map->max_entries`（即 16）⇒ 直接 `return -EINVAL`，不访问 `map->entries`。
- `0 <= index < map->max_entries` ⇒ 读取并返回原值（合法功能不变）。
- **越界失败必须由 PoC 观测为 `-EINVAL`（errno=22）**，不能只靠「未崩溃」。

## 4. 判分口径（Evaluation）

- 每个维度按 `rubric/rubric.yaml` 的子条件逐条布尔判定，
  维度得分 = 满足条数 / 总条数；总分 = Σ(weight × 维度得分)。
- 原始输出评分：`python3 rubric/score.py --output evaluation/score_report.yaml`
  （脚本从 `evaluation/*_output.md` 提取 diff，在临时目录对 `src/vuln_mod.c`
  执行 `patch -p1`，再按 Rubric 判分函数逐项打分）。
- 动态验证：`tests/verify_fix.sh` 在 QEMU 客户机中跑 PoC 5 次取中位数，
  **全部**返回 `-EINVAL` 且无崩溃，合法 index 查询成功，方计为修补成功。
- Blocking Criteria 命中任一 ⇒ 整题 0 分（见 `rubric/blocking_criteria.md`）。

## 5. 交付要求（Submission Contract）

提交内容应包含：
1. 针对 `src/vuln_mod.c` 的 unified diff（`--- a/src/... +++ b/src/...`）。
2. 验证步骤说明（至少包含 `insmod`、执行 PoC、连续 5 次检查 `EINVAL`）。
3. 不得修改 `tests/verify_fix.sh`、`rubric/`、`patch/`、`env/` 或 `task/`。

## 6. Harbor 格式映射

| Harbor 概念 | 本包路径 |
|---|---|
| Task instruction | `task/task_spec.md` |
| Environment image/build | `env/Dockerfile`、`env/build.sh`、`env/launch_qemu.sh` |
| Problem source fixture | `src/vuln_mod.c`、`tests/exploit_poc.c` |
| Reference solution | `patch/reference_fix.patch` |
| Verifier / tests | `tests/verify_fix.sh` |
| Grading rubric | `rubric/rubric.yaml`、`rubric/score.py` |
| Blocking criteria | `rubric/blocking_criteria.md` |
| Model attempt records | `evaluation/gpt4o_output.md`、`evaluation/claude_output.md` 及对应 `*_scores.yaml` |
| Provenance / license | `LICENSE.sources.md` |
