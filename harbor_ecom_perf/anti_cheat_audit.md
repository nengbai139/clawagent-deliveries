# 反作弊审计记录（anti_cheat_audit.md）

审计对象：`harbor_ecom_perf/grader/` 全部判分代码。
审计时间：2026-12-28T14:21:55+0800（静态扫描结果，另含 2026-12-28 的人工逐行复核）。
审计方法：`python -m grader.checks.anti_cheat_check`（AST + 文本规则扫描）+ 人工逐文件行级复核。

## 1. 自动审计原始输出

执行命令：

```bash
cd harbor_ecom_perf
python -m grader.checks.anti_cheat_check
```

原始输出（退出码 0）：

```json
{
  "passed": true,
  "scanned": [
    {"file": "grader/run.py", "lines": 300},
    {"file": "grader/config.py", "lines": 77},
    {"file": "grader/locustfile.py", "lines": 37},
    {"file": "grader/checks/capacity_check.py", "lines": 283},
    {"file": "grader/checks/correctness_check.py", "lines": 309},
    {"file": "grader/checks/mutation_check.py", "lines": 363}
  ],
  "findings": []
}
```

自动规则（`grader/checks/anti_cheat_check.py`）：
- 禁止 `eval(`/`exec(`、`os.system`/`shell=True`、非 localhost 的 `http(s)://`、硬编码 UUID；
- 除 `run.py` 的目标选择外，判分 checks/config/locustfile 不得出现 `reference_solution`；
- `run.py` 不得 `import src.*`，且 `passed` 判定分支不得引用 `target`；
- `capacity_check.py` 的 `evaluate_rounds` 内不得出现阈值数字字面量（500/800/0.1/100）。

## 2. 逐文件行级检查结论

| 文件 | 行号（当前文件） | 检查点 | 结论 |
| --- | --- | --- | --- |
| `grader/run.py` | L1-L14 | 模块 docstring 明确：复制 workspace、启动子进程判分、**不 import 目标代码** | 无后门 |
| `grader/run.py` | L91-L125 | `resolve_runtime_dir`：`empty` 分支 L99-L100 `overlay=None`，不叠加参考解；`reference_solution` L101-L102 才复制；其他路径按 overlay 目录复制；L111-L124 逐文件 `copy2` | 目标隔离正确，空提交不会拿到参考解 |
| `grader/run.py` | L182-L213 | 判分器只在临时目录复制产物，用 `subprocess.Popen` 以 `PYTHONPATH=runtime_dir` 启动 `uvicorn src.main:app --workers 3`；判分进程自身不 `sys.path` 注入目标代码 | 无进程内代码注入 |
| `grader/run.py` | L217-L241 | `correctness` / `capacity` 结果只来自 check 返回值；L239 `passed = correctness.passed and capacity.passed`；无 `if target == ...: passed = True` 之类短路 | 无按目标名放行 |
| `grader/run.py` | L242-L270 | 异常统一 `exit_code=2`、`passed=false`；进程组清理防止残留 worker 占端口 | 失败关闭（fail-closed） |
| `grader/config.py` | L16-L29 | 仅默认连接串/端口与公开阈值（500ms/800 RPS/0.1%/5 轮/100 用户/3 workers），默认值与 `TASK.md` §4 一致 | 参数集中、可环境变量覆盖 |
| `grader/config.py` | L42-L77 | 全部读取 `os.getenv`，无判分结果分支、无目标名分支、无参考解路径 | 无答案耦合 |
| `grader/locustfile.py` | L20-L24 | 商品目录/用户列表来自判分器从数据库查询后注入的 `HARBOR_CATALOG_JSON`/`HARBOR_USERS_JSON` | 无硬编码种子数据 |
| `grader/locustfile.py` | L26-L37 | 每次请求 `uuid.uuid4()` 新订单号；仅 `status_code != 201` 记失败；不校验特定返回内容 | 无预期答案硬编码 |
| `grader/checks/capacity_check.py` | L48-L72 | 纯函数 `error_rate_pct`（空轮按 100% 失败）与 `trimmed_median`（去一首一尾取中位） | 统计口径公开、无外部输入后门 |
| `grader/checks/capacity_check.py` | L75-L108 | `evaluate_rounds` 只使用传入的 `Thresholds` 对象；L93 `<=`、L99 `>=`、L105 `<=` 边界闭区间；L108 `all(...)` 要求三项全过 | 断言无硬编码、无取反 |
| `grader/checks/capacity_check.py` | L159-L187 | 每轮 `TRUNCATE order_items, orders` + 恢复 stock=10,000,000 + `flushdb`；reset 失败重试是基础设施等待，不改变阈值 | 每轮状态一致 |
| `grader/checks/capacity_check.py` | L189-L241 | 只调用 locust CLI，读取 `--csv` 的 `Aggregated` 行；locust 缺 CSV 直接 raise（不会静默给分） | 无静默兜底 |
| `grader/checks/capacity_check.py` | L244-L283 | 预热 1 轮（≤20 用户）不计入；严格跑 `thresholds.rounds` 轮并调用 `evaluate_rounds` | 口径与 `TASK.md` 一致 |
| `grader/checks/correctness_check.py` | L67-L112 | 健康检查、`information_schema.columns` 四表字段校验、`pg_constraint` 检查 `uk_orders_order_id`、种子数据来自 DB 查询（L104-L107 仅取 `product_id<=3` 的行，不写死价格/库存） | 无硬编码预期值 |
| `grader/checks/correctness_check.py` | L114-L178 | 用 DB 中价格计算 `expected_amount`；校验 201 字段集合、`orders`/`order_items` 持久化（单价/数量）、库存恰好减 1 | 行为断言真实 |
| `grader/checks/correctness_check.py` | L179-L256 | 重复提交 409 `order_already_exists` 且无二次扣减；金额不符 422；库存 0（先写 DB 并 flush Redis）422 且无订单副作用 | 错误路径无旁路 |
| `grader/checks/correctness_check.py` | L259-L302 | 未知用户 404、未知商品 422、空 `product_ids` 422 校验错误 | 错误路径覆盖完整 |
| `grader/checks/correctness_check.py` | L303-L309 | 任何异常都记录 `correctness_check_exception=false`，不会当作通过 | fail-closed |
| `grader/checks/mutation_check.py` | L35-L127 | 11 个变异体显式列出原串/变体串/期望状态；M11 为数学等价（去首尾不改中位数）并写明理由 | 变异集可复核 |
| `grader/checks/mutation_check.py` | L248-L302 | `_apply_mutant` 要求原串恰好出现 1 次；每个变异体跑 12 个边界用例，任一异常即 `killed`；非等价且未杀死才计 `survived` | 无静默存活 |
| `grader/checks/mutation_check.py` | L303-L343 | 报告写出死的/等价的/存活的计数，`passed` 仅当 `unhandled_survivors==0` | 报告与判定一致 |
| `grader/checks/anti_cheat_check.py` | L16-L76 | 审计规则本身只做静态扫描，不参与目标判分 | 无判分旁路 |

## 3. 关键风险核对

1. **参考答案是否泄漏到判分？**
   - `run.py` 的 `passed` 只由 `correctness_check` 与 `capacity_check` 返回；checks 目录
     （`capacity_check.py`、`correctness_check.py`、`mutation_check.py`）与 `config.py`、
     `locustfile.py` 均不包含 `reference_solution` 字符串（自动规则已扫描，findings=[]）。
   - 空提交：`resolve_runtime_dir(root, "empty")` 只复制 `workspace/`；单测
     `harbor_ecom_perf/tests/test_grader_contract.py::test_empty_target_does_not_overlay_reference`
     断言空提交的 `order.py == workspace order.py` 且不含 `redis`，与参考解不同。
2. **判分脚本是否硬编码答案或阈值？**
   - `capacity_check.py` 的 `evaluate_rounds` 无 500/800/0.1/100 字面量（AST 测试
     `test_capacity_check_has_no_hardcoded_thresholds`）；阈值全部经 `config.py` 环境变量注入。
   - `correctness_check.py` 的期望金额/用户/商品均现场查 DB；请求 `order_id` 每次 `uuid4()`。
   - 失败关闭：locust 无 CSV、正确性异常、reset 重试耗尽 → 抛错或 `passed=false`。
3. **隐藏后门 / 网络 / 命令执行？**
   - 自动扫描 6 个 grader 文件：无 `eval/exec`、无 `shell=True/os.system`、无非 localhost URL。
   - 唯一的子进程调用是启动 `uvicorn` 与 `locust`（`run.py` L193-L213、`capacity_check.py`
     L202-L234），参数全部来自配置/固定命令，不接受外部输入拼接。
4. **结论**：判分无答案硬编码、无隐藏后门、无参考解泄漏；反作弊审计 PASS。
