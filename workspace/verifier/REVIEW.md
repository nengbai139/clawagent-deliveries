# Verifier 独立设计复核清单

- 设计者：出题方与复核方分离；verifier 只通过 HTTP 与浏览器访问候选 workspace，不 import 任何被测项目内部类。
- 所有数值都在运行时读取（`GET /api/members/{id}`、`GET /api/members/{id}/renewals`），不写死种子金额/到期时间。
- 阈值/轮次/并发数/工作目录/端口全部由环境变量承载，见 `harness.py::WorkspaceConfig`。
- 复核项：

| # | 复核点 | 结论 |
|---|---|---|
| 1 | 是否覆盖功能（成功续费、404、422 金额、冻结会员、409 冲突） | 是：`test_renewal_functional.py` F01–F06 |
| 2 | 是否覆盖页面交互（成功刷新、连续续费、409 文案、0 金额） | 是：`test_renewal_functional.py` U01–U04（Playwright/Chromium） |
| 3 | 是否覆盖事务原子性（失败不留下订单/记录） | 是：`test_inactive_member_rejected_atomically` |
| 4 | 是否覆盖并发正确性（无丢更新、同版本单赢家、5 轮取中位数） | 是：`test_renewal_concurrency.py` C01–C02 |
| 5 | 是否覆盖性能/交互口径（P95、错误率、中位数、可覆盖阈值） | 是：`B5_P95_THRESHOLD_MS` / `B5_ERROR_RATE_MAX` / `B5_CONCURRENCY_ROUNDS` |
| 6 | 迁移在空库/旧库可应用且可回滚 | 是：`test_migrations.py`（H2 始终；PostgreSQL 设 `B5_PG_ADMIN_URL` 时） |
| 7 | 不完整实现/规避实现必红 | 是：`test_no_bypass.py`（初始 workspace、仅改前端、只加锁无事务、硬编码 stub） |
| 8 | 不同正确实现均通过 | 是：`test_reference_parity.py`（JdbcTemplate + TransactionTemplate + 不同前端写法） |
| 9 | 是否卡实现细节 | 否：只断言 HTTP 契约、数据库可见状态与页面 `data-testid` 行为，不检查类名/方法名/SQL 写法 |
| 10 | 黑盒性 | 是：`test_*.py` AST 扫描无硬编码 host/port；候选可执行文件由 `harness.py` 启动 |
