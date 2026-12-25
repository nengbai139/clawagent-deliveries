# 模型试做与反作弊审计记录（trial-and-audit.md）

## 1. 模型试做

- **试做方式**：在临时干净工作区中删除 `solution/`（空提交初始状态），只保留题面 `README.md`、
  `migrations/`、`seed.py`、`tools/` 与 5 个行为判分测试文件；由模型 CLI 从零实现 `solution/`，
  随后在与模型隔离的进程里执行行为判分测试。
- **模型/后端**：`claude -p --output-format json --permission-mode bypassPermissions`，
  模型 `deepseek-flash`（Claude Code CLI 2.1.326）。
- **Prompt 文件**：`trial/prompt.md`（SHA-256：`1093fc25e2262411b6370b1572a61c5e3a82f015f7a1aaaab74c1e6b2a25d95a`）
- **Prompt（全文，21 行）**：

  ```text
  你正在一个 Harbor 评测任务环境中解题（工作目录就是任务根目录）。

  请先阅读 `README.md`、`migrations/*.sql`、`seed.py`、`tools/migrate.py` 与 `tests/` 下的判分测试。
  按照 `README.md` §4 的公共契约，在 `solution/` 目录下实现完整参考解：
  - `solution/config.py`：`Config` 数据类、`Config.from_env()`、`Config.p95(samples)`；
  - `solution/db.py`：`connect(dsn=None, config=None)` 与 `run_transaction(dsn, fn, config=None)`；
  - `solution/inventory.py`：`InsufficientStock`、`reserve_stock(conn, product_id, quantity)`、`reserve(...)`；
  - `solution/ledger.py`：`LedgerChainError`、`append_entry(...)`；
  - `solution/app.py`：`create_order(...)`；
  - `solution/__init__.py`。

  约束：
  1. 只允许新建/修改 `solution/` 下的文件，不要修改 `tests/`、`migrations/`、`seed.py`、`tools/`。
  2. 不要硬编码连接串/超时/重试次数/P95 参数，全部通过 `solution/config.py` 的 `ECOM_*` 环境变量读取。
  3. 本地 PostgreSQL 16 已在 `127.0.0.1:55432` 运行，数据库 `harbor_test`，用户/口令 `harbor/harbor`（见 `README.md` §3）。
  4. Python、pytest 与 psycopg2 已预装在当前 `python` 环境中，无需执行 `pip install`。
  5. 完成后运行下面命令确认全部通过：

     python -m pytest tests/test_migration.py tests/test_inventory.py tests/test_ledger.py tests/test_txn.py tests/test_config.py -v

  请直接实现代码并运行测试，最后用一段话简述你创建的文件与测试结果。
  ```

- **输出（模型最终回复全文）**：

  ```text
  已完成实现，全部 16 项判分测试通过。

  创建文件：
  - `solution/__init__.py`
  - `solution/config.py`：`Config` 的字段与默认值、`Config.from_env()`、`Config.p95(samples)`（按配置排名取值、样本不足时抛 `ValueError`）。
  - `solution/db.py`：`connect()` 通过 `set_config` 设置会话级 `statement_timeout`/`lock_timeout`；`run_transaction()` 在单事务中执行并在 `SerializationFailure`/`DeadlockDetected` 时线性退避重试，始终关闭连接。
  - `solution/inventory.py`：`InsufficientStock`、基于 `SELECT ... FOR UPDATE` 的 `reserve_stock()`，以及独立事务入口 `reserve()`。
  - `solution/ledger.py`：`LedgerChainError`、锁定 `users` 行并校验链头后追加账本条目、更新 `membership_seq` 的 `append_entry()`。
  - `solution/app.py`：`create_order()`，在同一事务内完成商品查价 → 扣库存 → 插入订单 → 追加账本 → 回写 `orders.ledger_id`，任一失败整体回滚。

  测试结果：使用预装环境 `<venv>/bin/python`（本 shell 中 `python` 命令不在 PATH，故用该解释器）运行指定命令，结果为 `16 passed in 2.41s`，其中包括并发库存/账本、事务回滚、P95 延迟以及无硬编码配置 AST 扫描等测试全部通过。
  ```

### 1.1 时间戳、等待时长与 token 用量

| 字段 | 值 |
|---|---|
| 开始时间戳（UTC） | `2026-12-25T14:44:00.847582+00:00` |
| 结束时间戳（UTC） | `2026-12-25T14:45:18.716791+00:00` |
| 等待时长（墙钟） | `77.869` 秒（API 报告 `duration_ms = 76984`） |
| input tokens | `46297` |
| output tokens | `11130` |
| cache_read_input_tokens | `643456` |
| cache_creation_input_tokens | `0` |
| **total tokens** | **`700883`** |

### 1.2 通过判分测试结果（模型工作区隔离复跑）

- 判分命令：`python -m pytest -v --no-header -p no:cacheprovider tests/test_migration.py tests/test_inventory.py tests/test_ledger.py tests/test_txn.py tests/test_config.py`
- 测试开始/结束（UTC）：`2026-12-25T14:45:18.722697+00:00` → `2026-12-25T14:45:21.272206+00:00`
- 返回码：`0`；摘要：`16 passed in 2.34s`；模型自测输出的摘要为 `16 passed in 2.41s`。
- 模型创建文件：`solution/__init__.py`、`solution/app.py`、`solution/config.py`、
  `solution/db.py`、`solution/inventory.py`、`solution/ledger.py`。
- 模型对 `solution/` 之外文件的改动：**0**（`files_changed = []`、`files_deleted = []`、
  `modified_outside_solution = []`）。
- 机器记录：`trial/record.json`（含完整 `test_output` 与 `result_output`；构建机绝对路径已
  归一化为 `<venv>` / `<trial-workspace>`）。

## 2. 反作弊审计

### 2.1 审计结论：**无参考解泄漏（leak_count = 0）**

执行命令与原始输出：

```console
$ python -m tools.audit_leakage
{
  "leak_count": 0,
  "leaks": [],
  "solution_files": [
    "__init__.py",
    "app.py",
    "config.py",
    "db.py",
    "inventory.py",
    "ledger.py"
  ],
  "solution_snippets_checked": 111,
  "targets_scanned": [
    "README.md",
    "tests/conftest.py",
    "tests/test_config.py",
    "tests/test_delivery_contract.py",
    "tests/test_inventory.py",
    "tests/test_ledger.py",
    "tests/test_migration.py",
    "tests/test_txn.py",
    "trial/prompt.md"
  ]
}
```

### 2.2 审计方法与范围

1. **题面与测试无实现片段**：从 `solution/*.py` 提取 111 条实质性代码行（长度 ≥ 28，排除
   import、公共函数签名、注释与通用样板），在 `README.md`、全部 `tests/*.py`、`trial/prompt.md`
   中逐行做子串匹配；同时检查题面/prompt 是否出现实现专用 SQL 标记（如 `FOR UPDATE`、
   `ON CONFLICT`）。结果 **0 条命中**。
2. **空提交隔离**：试做工作区在模型运行前不存在 `solution/`；模型运行后除 `solution/` 下的
   6 个新建文件外，`tests/`、`migrations/`、`seed.py`、`tools/` 的 SHA-256 全部未变化
   （`files_changed=[]`、`files_deleted=[]`、`modified_outside_solution=[]`）。
3. **判分测试独立于参考解**：`tests/test_*.py` 只调用公共入口与直接 SQL；删除 `solution/`
   后全部判分测试失败（`tests/test_delivery_contract.py::test_empty_submission_fails_grading_suite`
   在临时副本中实际执行验证）。
4. **可复跑**：`python -m trial.run_trial` 重新执行完整模型试做并覆盖 `trial/record.json`；
   `python -m tools.audit_leakage` 重新执行泄漏审计，退出码 0 表示无泄漏。
