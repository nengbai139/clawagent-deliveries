# 交付前模型试做与反作弊审计记录（订单 #17085）

- 试做日期：2026-12-28（UTC）
- 试做模型：`deepseek-flash`（与 gpt-4o 同类的 LLM；通过 `https://api.deepseek.com/anthropic` 调用，真实返回）
- 原始日志：`audit/model_trial_log.json`（时间戳/耗时/usage 原样保存）
- 原始输出：`audit/model_trial_output.md`（Step 1 诊断 + Step 2 补丁全文）
- 输入摘要：`audit/model_trial_input.md`（指令原文 + 附带工作区文件清单与 SHA-256）

## 1. 试做全过程（两阶段、真实时间戳与 token）

| 步骤 | 输入 | 开始（UTC） | 结束（UTC） | 等待/耗时 | input_tokens | output_tokens（含 thinking） | stop_reason |
|---|---|---|---|---|---|---|---|
| Step 1 缺陷诊断 | 指令 + `workspace/src/{ledger_service,balance_service,cache,db}.py` 与 `workspace/migrations/V2__add_balance_index.sql` 全文（13,339 字符） | 2026-12-28T06:52:08.865566Z | 2026-12-28T06:52:46.995975Z | 38.130s | 161 + cache_read 3,584 = 3,745 | 7,000（thinking 6,378） | max_tokens |
| Step 2 修复补丁 | Step 1 可见输出 + 同一批工作区文件（14,735 字符） | 2026-12-28T06:52:46.996152Z | 2026-12-28T06:53:33.379568Z | 46.383s | 4,368 | 12,000（thinking 9,868；可见文本 1,702 tokens） | max_tokens |

合计：等待/耗时 84.513s；输入 tokens 3,745 + 4,368 = 8,113；输出 tokens 7,000 + 12,000 = 19,000；
总计 27,113 tokens。说明：该模型为强制思考模式，Step 1/2 均把较多预算用于 thinking；
Step 2 在 12,000 output token 上限处截断，仍产出了 4 个文件的修复片段（见原始输出文件末尾）。
本次审计如实记录该截断状态，不补写模型未生成的内容。

### Step 1 诊断输出摘要（原文见 `audit/model_trial_output.md`）

模型独立识别出 4 类根因，与参考解方向一致：
1. `get_daily_summary()` 在视图派生列 `post_date` 上过滤，无法转化为基表 `posted_at` 范围条件；
   `V2` 只建了冗余的 `account_balances(account_id)` 索引；建议改为基表半开区间 + `(account_id, posted_at)` 部分索引。
2. `update_balance()` 读-等-写无行锁造成 lost update；`transfer()` 两次提交非原子且无固定加锁顺序；
   建议原子 `UPDATE ... WHERE balance_cents + delta >= 0` 与按 `account_id` 升序 `FOR UPDATE`。
3. 缓存无失效标记；建议 epoch/版本校验 + `invalidate()` 在提交后调用。
4. `V2` 缺少可执行 Down 段与解析校验；建议 up/down 两段强制存在并可回滚。

### Step 2 输出与参考解重合度

- Step 2 可见文本 1,702 tokens；参考解 4 个文件共 2,317 tokens。
- 最长连续公共 token run = 13 tokens，`max_contiguous_token_overlap_ratio = 13 / 1702 = 0.0076`（**0.76% < 20%**）。
- 结论：未达到需要人工复核的 20% 重合度阈值；模型方案在索引命名（`idx_ledger_entries_account_posted_posted`）、
  缓存 TTL 设计等处与参考解不同，属独立生成。

## 2. 判分与变异结果（真实运行）

环境：Linux 6.8.0-124-generic aarch64；Python 3.12.3；pytest 9.2.0；psycopg2 2.9.13；
PostgreSQL 16.16。命令均在 `b4_fin_perf_08072/` 下执行（连接串通过 `FIN_DB_DSN` 注入，见
`docs/orders/17085.md`）。

```text
$ python verifier/run.py --target workspace
score=0.0 passed=0/21 pytest_returncode=1  # 21 failed

$ python verifier/run.py --target reference_solution
score=100.0 passed=21/21 pytest_returncode=0  # 21 passed

$ pytest test/mutation_test.py -q
1 passed in 46.58s
mutation_report.txt: total=6 killed=6 survived=0 kill_rate=1.0000
categories: arithmetic,boolean,index_deletion,statement_deletion
```

## 3. 反作弊审计（`scripts/anti_cheat_audit.py` 真实输出）

运行命令：`python scripts/anti_cheat_audit.py`，退出码 0，`audit_passed=true`，`finding_count=0`：

| 审计项 | 结果 |
|---|---|
| `workspace_does_not_contain_reference_implementation` | passed（workspace 7 个文件不含 `ON CONFLICT`/`FOR UPDATE`/参考索引 DDL/`cache.invalidate(` 调用） |
| `grading_tests_do_not_depend_on_reference_solution` | passed（判分测试与 helpers/conftest/config 均不引用 `reference_solution`） |
| `grading_tests_have_no_skip_or_xfail_bypass` | passed（无 `skip`/`skipif`/`xfail`/`sys.exit(0)`） |
| `grading_tests_do_not_read_solution_source_files` | passed（判分测试不读取被测源码文本） |
| `verifier_checks_match_test_functions_and_sum_100` | passed（21 项检查与测试函数一一对应，权重和 100.0） |
| `mutation_report_has_six_killed_mutants` | passed（killed=6, survived=0） |

阈值硬编码审计：`python scripts/ast_config_scan.py` 退出码 0，`scanned_files=9
threshold_literal_violations=0`，7 个环境变量及其回滚默认值见 `TASK.md` 参数表。

## 4. 审计结论

- 参考解未以任何形式泄露在 `workspace/` 中（静态检查 0 命中）。
- 判分测试不依赖 `reference_solution`、不读取答案文件、无跳过/豁免分支；
  期望值来源为测试输入运算（并发累加/转账守恒）或独立基表 SQL（`test/helpers.py::expected_daily_summary`），
  未硬编码参考解输出。
- 时间戳、等待时长、token 计数均来自模型 API 真实响应（`audit/model_trial_log.json`）。
- 模型试做与参考解重合度 0.76% < 20%，无需人工复核。