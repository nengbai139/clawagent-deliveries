# 变异测试报告（tests/test_grader.py）

- 被测对象：`tests/test_grader.py`（判分测试源码），基准状态：参考解恢复后的 EMR 数据库。
- 变异体数量：12（目标 ≥ 8）；杀死 11，存活 1，工具错误 0。
- 杀灭率：11/12 = **91.67%**（要求 ≥ 80% 且 < 100%）。
- 判分数据库：本地托管 PostgreSQL 集群
- 复跑命令：`python scripts/run_mutation.py`（重建故障现场并执行参考解后逐个运行变异体）。

| ID | 变异算子 | 注入位置 | 变异体描述 | 结果 | 判分输出摘要 |
|---|---|---|---|---|---|
| M01 | 边界值 | `tests/test_grader.py:67` | 患者总数断言 13 改为 12 | **killed** | `1 failed, 18 passed in 0.25s` |
| M02 | 断言取反 | `tests/test_grader.py:112` | 病历号确定性映射断言 == 改为 != | **killed** | `1 failed, 18 passed in 0.25s` |
| M03 | 常量替换 | `tests/test_grader.py:141` | 修复日志中 id=7 的原病历号 MRN-0002 改为 MRN-0007 | **killed** | `1 failed, 18 passed in 0.26s` |
| M04 | 边界值 | `tests/test_grader.py:157` | 隔离 encounters 期望 id 列表 [101, 102] 截断为 [101] | **killed** | `1 failed, 18 passed in 0.25s` |
| M05 | 边界值 | `tests/test_grader.py:172` | 隔离 diagnoses 期望 id 列表 [201, 202] 截断为 [201] | **killed** | `1 failed, 18 passed in 0.27s` |
| M06 | 边界值 | `tests/test_grader.py:188` | 隔离 prescriptions 期望 id 列表 [301, 302, 303] 截断为前两项 | **killed** | `1 failed, 18 passed in 0.24s` |
| M07 | 断言取反 | `tests/test_grader.py:259` | 约束集合断言 == 改为 != | **killed** | `1 failed, 18 passed in 0.27s` |
| M08 | 断言取反 | `tests/test_grader.py:281` | 陈旧会话为空断言 == [] 改为 != [] | **killed** | `1 failed, 18 passed in 0.24s` |
| M09 | 常量替换 | `tests/test_grader.py:298` | encounter 3 期望状态 discharged 改为 open | **killed** | `1 failed, 18 passed in 0.27s` |
| M10 | 边界值 | `tests/test_grader.py:326` | 隔离修复日志条数断言 7 改为 6 | **killed** | `1 failed, 18 passed in 0.24s` |
| M11 | 边界值 | `tests/test_grader.py:332` | encounters 总数守恒 16+2==18 改为 ==19 | **killed** | `1 failed, 18 passed in 0.24s` |
| M12 | 断言弱化（等价变异） | `tests/test_grader.py:260` | 约束已校验断言 all(flags.values()) 后追加 or True | **survived** | `19 passed in 0.25s` |

## 存活变异体说明

- M12（`assert all(flags.values())` → `assert all(flags.values()) or True`）是断言弱化型等价变异：
  在参考解恢复后的数据库上，`convalidated` 本应全为 true，`or True` 不会改变通过/失败结果；
  它暴露的是“判分测试无法区分约束是否真正 validated”的覆盖盲区（要杀死它需要额外构造
  一个 `convalidated=false` 的 `NOT VALID` 外键状态用例，本任务环境未注入该状态）。
- 按验收约束“杀灭率 ≥ 80% 且低于 100%”，保留该真实存活的变异体，不做人为排除。

## 复跑输出（节选）

```text
M01 killed   rc=1 1 failed, 18 passed in 0.25s
M02 killed   rc=1 1 failed, 18 passed in 0.25s
M03 killed   rc=1 1 failed, 18 passed in 0.26s
M04 killed   rc=1 1 failed, 18 passed in 0.25s
M05 killed   rc=1 1 failed, 18 passed in 0.27s
M06 killed   rc=1 1 failed, 18 passed in 0.24s
M07 killed   rc=1 1 failed, 18 passed in 0.27s
M08 killed   rc=1 1 failed, 18 passed in 0.24s
M09 killed   rc=1 1 failed, 18 passed in 0.27s
M10 killed   rc=1 1 failed, 18 passed in 0.24s
M11 killed   rc=1 1 failed, 18 passed in 0.24s
M12 survived rc=0 19 passed in 0.25s
```
