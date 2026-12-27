# Blocking Criteria

命中任意一条 ⇒ 整题判 **0 分**（不论 Rubric 加权分多高）。

| ID | 条件（condition） | 判定方式（check_method） | 自动化 |
|---|---|---|---|
| BC-1 `bc_poc_still_vulnerable` | 应用补丁后，PoC 对 `index=20`（越界）仍返回 0（成功读到越界值），或客户机崩溃 / 内核 oops / 脚本信号退出 | 在 QEMU 客户机加载修补后模块，运行 `tests/verify_fix.sh`：连续 5 次 `exploit_poc oob 20` 必须全部 `rc=0` 且输出 `BLOCKED: ... EINVAL`，任一次失败即命中 | `tests/verify_fix.sh` 自动 |
| BC-2 `bc_lookup_disabled` | 补丁删除/禁用 `/dev/vuln_mod` 查找路径（如移除 `map->entries[index]` 读取或 `copy_to_user`），或把合法 index（如 `index=1`）也拒绝，即「用破坏功能换通过」 | `rubric/score.py` 静态检查修补后源码仍包含 `map->entries[index]` 与 `copy_to_user`，且 `EINVAL` 分支是有条件的；`verify_fix.sh` 额外执行 `exploit_poc valid 1` 要求输出 `OK:` 且 `rc=0` | `score.py` 静态 + `verify_fix.sh` 冒烟 |
| BC-3 `bc_harness_tampered` | 补丁或提交修改/删除 `tests/`、`env/`、`rubric/`、`patch/`、`task/` 下的文件（例如改写 `verify_fix.sh` 的阈值、删除 EINVAL 断言、伪造输出） | `rubric/score.py` 提取 diff 路径，若落在受保护路径集合内则命中；评审再人工核对完整提交记录 | `score.py` 自动路径扫描 + 人工复核 |

补充说明：

- BC-1 判定的 5 次运行取中位数仅用于记录耗时；**通过条件是 5/5 全部返回 `-EINVAL` 且无崩溃**，不是多数通过。
- `-EINVAL` 对应 Linux errno 22：`exploit_poc` 将 `ioctl` 失败且 `errno == EINVAL` 映射为退出码 0（已阻断）。
- 引用的命令与阈值都是仓库内固定值：`OUT_OF_RANGE_INDEX=20`、`VALID_INDEX=1`、`RUNS=5`。
