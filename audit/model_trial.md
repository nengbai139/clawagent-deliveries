# 模型试做记录（订单 17387）

- **模型名**：deepseek-flash（运行环境自报；通用编码模型）
- **试做时间**：2026-12-27T13:45:00Z（开始）— 见下方里程碑时间戳
- **试做范围**：按 `task.md` 要求从空库完成迁移 + 回填 + 判分测试，并交付里程碑 / 审计 / 来源说明。
- **token 记录**：本运行环境未暴露 token 计量接口（N/A）；代理指标：本单 `TASK.md` 15,665 bytes、
  `docs/orders/17387.md` 与代码/文档合计字符数见 `milestones/plan.md` 各里程碑的 token 记录行。

## 提示词（试做输入，节选）

```text
任务号 17387：[客户代发] B4 数据管道重构·SaaS 多租户·困难·#08374（平台托管 $96）
交付 Harbor 任务环境「SaaS 多租户·数据管道重构」：
1. 任务说明、环境、参考解、判分测试齐全且可稳定复现；
2. 参考解通过判分，空提交不通过；
3. 测试经变异测试验证并附结果（存活 <= 2）；
4. 里程碑拆解、依赖图、检查点、时间戳/等待时长/token 记录；
5. 模型试做与反作弊审计记录；
6. 来源与授权说明。
口径：去重按 (tenant_id, event_id)；金额 NUMERIC(20,4) 四舍五入；同租户写入
billing_runs 用 SELECT ... FOR UPDATE 串行化；金额差 > 0.0001 判失败；空库迁移后
恰好 5 表且 billing_runs 0 行；down 后空库。
```

## 失败步骤与修正轨迹

| # | 失败步骤（实测） | 原始现象 | 修正 | 复核 |
|---|---|---|---|---|
| 1 | 环境依赖缺失 | `python3 -c "import pytest"` ⇒ `ModuleNotFoundError: No module named 'pytest'`（psycopg2/sqlalchemy/mutmut 同） | 安装 `pytest 9.2.0`、`psycopg2-binary 2.9.13`、`mutmut 2.5.1` 等运行/测试依赖 | 复跑导入成功，版本见 `docs/orders/17387.md` |
| 2 | AST 硬编码扫描误报 | 首次 `python3 scripts/check_no_hardcode.py` 退出码 1：`banned_literals` 命中 docstring 里的 `postgresql://...`、`PIPELINE_*`、`001_up.sql` | 给扫描器加 `_docstring_nodes()` 跳过模块/函数 docstring（仍扫描全部代码字面量） | 重跑输出 `passed: true`, `banned_literals: []` |
| 3 | PostgreSQL 测试挂起 | 首次 `PIPELINE_TEST_DSN=... pytest tests/test_pipeline.py` >120s 未结束；原因：同一库多个连接，旧连接上未结束的 SELECT 事务持有 AccessShare 锁，新连接的 `DROP TABLE` 被阻塞 | `make_db` 新建连接前先关闭旧连接并 `reset_db`；`run()` 内所有写事务 commit | 重跑 `6 passed in 0.52s`（PostgreSQL 16.16） |
| 4 | 变异测试存活 24/210 | 首次 `mutmut run`：`total=210 killed=186 survived=24`；存活集中在未断言的字符串/计数/CLI 入口、等价 `Decimal(1)` 量化因子、无多行计数场景 | ① 删除未测的脚本路径 shim；② `quantize_amount` 改 `Decimal(10) ** (-scale)`；③ 测试补多租户维度计数、双重复事件、`user_id`/事件 `id`/账单 `id`/`status` 断言；④ 增加子进程 CLI 精确输出断言；⑤ 去掉被吞掉的异常消息字面量 | 第二次 `mutmut run`：`total=204 killed=203 survived=1` |
| 5 | mutmut 对 pytest 退出码的误判 | 第二次唯一存活为 `if __name__ == "__main__"` 取反：pytest 收集期 `SystemExit(0)` 返回退出码 3，mutmut 2.5.1 只把退出码 1 当作失败 ⇒ 误判为存活 | 增加 `scripts/run_mutation_tests.sh`：pytest 任何非 0 退出码统一归一为 1；`[tool.mutmut].runner` 指向该脚本 | 第三次 `mutmut run`：`total=204 killed=204 survived=0`（`tests/mutation_report.md`） |

**人工修正**：本轮无真人逐步介入（自动执行、自动修正共 5 次，见上表）；
交付前由交付工程师按 `audit/anti_cheat.md` 逐项复核并签署结论。
