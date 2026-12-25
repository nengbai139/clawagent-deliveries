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
