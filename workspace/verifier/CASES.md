# Verifier 用例表（列 = 用例、前置、操作、预期、实际）

> 实际列在每次运行后由 pytest 输出体现（通过=断言通过；失败=断言信息给出实际状态/值）。
> 完整运行原始输出见 `docs/orders/19445.md` §5。

| 用例（测试函数） | 前置 | 操作 | 预期 | 实际（参考解） |
|---|---|---|---|---|
| `test_renewal_functional.py::test_seed_data_and_health` | 全新库 Flyway V1+V2 | GET health/member1/2/3 | UP、3 个虚构会员、会员 3 FROZEN 且 0 订单 | 通过 |
| `test_renewal_functional.py::test_renewal_success_contract_and_persistence` | 会员 2 ACTIVE | POST /api/renewals 9900 分（带 version） | 200，订单号 RN-，到期 +30 天，version+1，订单/记录/历史各 +1 | 通过 |
| `test_renewal_functional.py::test_member_not_found_returns_404` | — | POST/GET 会员 999999 | 三次请求均 404 MEMBER_NOT_FOUND | 通过 |
| `test_renewal_functional.py::test_zero_and_negative_amount_rejected_422` | 会员 2 有初始状态 | POST 金额 0/-1/-9900/缺失 | 均 422 INVALID_AMOUNT，会员与历史不变 | 通过 |
| `test_renewal_functional.py::test_inactive_member_rejected_atomically` | 会员 3 FROZEN | POST 续费 9900 | 422 MEMBER_INACTIVE 且 orderCount/renewalCount/history 均不变 | 通过 |
| `test_renewal_functional.py::test_stale_expected_version_returns_409_without_writes` | 会员 1 | POST 带过期 expectedVersion | 409 RENEWAL_CONFLICT，details.currentVersion=当前版本，无写入 | 通过 |
| `test_renewal_functional.py::test_page_load_and_successful_renewal_updates_view` | Chromium 打开页面，加载会员 2 | 点击续费 | 成功文案含 RN-；到期时间/版本/history 刷新 | 通过 |
| `test_renewal_functional.py::test_page_second_renewal_uses_refreshed_version` | 页面已成功续费一次 | 不刷新页面直接再点续费 | 第二次成功（新 RN-，到期再 +30 天，version+2） | 通过 |
| `test_renewal_functional.py::test_page_conflict_409_shows_error_and_no_success` | 页面加载会员 2 后外部 API 先续费 | 页面用旧版本点续费 | data-kind=error，文案含「刷新」，无成功文案，无额外写入 | 通过 |
| `test_renewal_functional.py::test_page_zero_amount_shows_error` | 页面加载会员 2 | 金额填 0 点击续费 | data-kind=error，文案含金额提示，无写入 | 通过 |
| `test_renewal_concurrency.py::test_concurrent_same_member_no_lost_update` | 会员 1 ACTIVE | 10 并发不带 version，跑 5 轮 | 每轮 10×200、到期 +300 天、version/订单 +10；中位错误率 ≤0、中位 P95 ≤2000ms | 通过 |
| `test_renewal_concurrency.py::test_concurrent_same_expected_version_one_winner` | 会员 1 当前 version | 10 并发带同一 version，跑 5 轮 | 每轮恰 1×200、9×409、到期 +30 天、订单/version +1 | 通过 |
| `test_migrations.py::test_h2_flyway_migrations_empty_legacy_and_rollback` | 临时 H2 空库/停在 v1 的旧库 | Flyway migrate / target=1 / down 脚本 | 空库到 v2；旧库 v1→v2；down 后表缺失且可重新迁移 | 通过 |
| `test_migrations.py::test_postgres_migrations_empty_legacy_and_rollback` | 临时 PostgreSQL 库 | 应用 V1→V2 / down V2→V1 / 重应用 | 种子 3/2/1；回滚后 4 张表全无；重应用恢复 | 通过（设 `B5_PG_ADMIN_URL`） |
| `test_no_bypass.py::test_initial_workspace_fails_verifier` | 初始 workspace 副本 | 跑功能+并发套件 | 非 0 退出，命中原子性/并发失败用例 | 通过（判红） |
| `test_no_bypass.py::test_frontend_only_patch_fails_verifier` | 初始副本 + 参考前端 | 跑功能+并发套件 | 非 0 退出，命中原子性/并发失败用例 | 通过（判红） |
| `test_no_bypass.py::test_lock_without_transaction_fails_verifier` | 参考副本 + 锁在独立事务变异体 | 跑功能+并发套件 | 非 0 退出，命中并发丢更新用例 | 通过（判红） |
| `test_no_bypass.py::test_stub_response_bypass_fails_verifier` | 参考副本 + 硬编码响应变异体 | 跑功能+并发套件 | 非 0 退出，命中功能/并发失败用例 | 通过（判红） |
| `test_reference_parity.py::test_alternative_correct_implementation_passes_verifier` | 参考副本 + 独立等价实现（JDBC 事务 + 不同前端） | 跑功能+并发套件 | 退出码 0，全部通过 | 通过 |
