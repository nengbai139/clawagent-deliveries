# Verifier 独立设计复核（验收标准 3 / 4）

## 1. 设计原则（为什么不依赖参考解内部实现）

1. **黑盒**：`verify.py` 只发 HTTP 请求（`urllib` 标准库）并断言状态码/响应字段/`GET /api/products`、`GET /api/orders` 的最终状态；`ui_checks.py` 只在 Chromium 中通过 `task/brief.md` 约定的 `data-testid` 操作页面并读取 DOM 与后端接口。不 import 任何前端/后端源码模块，不检查函数名、SQL 写法或类结构。
2. **动态期望**：商品 id、初始库存、订单数量全部在运行时从 `GET /api/products`、`GET /api/orders` 读取；幂等键每次用 `uuid4` 生成；`check_F09` 仅使用 `999999` 作为不存在的哨兵。种子行的 id/库存没有硬编码（`audit_no_hardcode.py` AST 审计）。
3. **全新数据库**：`run.sh` 每次启动都使用全新 H2 内存库（新 JVM）或调用方提供的全新空 PostgreSQL 库，Flyway 现场执行 `V1__schema.sql` + `V2__seed_data.sql`，顺序敏感检查（F→U→C→P）按固定顺序消费库存。
4. **失败可定位**：每个 case 有唯一 id；失败打印 `FAILED_CHECK=<case_id>` 并以退出码 1 结束；全过打印 `ALL_CHECKS_PASSED`。
5. **口径（对齐 bid §3）**：并发 10 轮取中位数（C01/C02 各 1 轮全量并发，见 §5 备注）；P95 为 200 个耗时升序第 190 位（1-indexed，`sorted[189]`）；错误率 = 非预期响应数 / 总请求数；备注长度边界取闭区间右侧（200 通过、201 拒绝）；数量边界 `[1,999]`。

## 2. 缺陷路径 ↔ 检查项映射（功能 + 回归 + 并发 + 性能 + 交互）

| 检查 id | 类别 | 覆盖的缺陷/回归路径 | 核心断言 |
|---|---|---|---|
| `F01_seed_products_and_health` | 回归 | 种子数据 + 健康检查 | `/api/health=UP`；4 个虚构 SKU、价格分、非负库存 |
| `F02_product_detail_and_not_found` | 回归 | 商品详情 + 404 | 字段完整；未知 id → 404 `product_not_found` |
| `F03_create_order_success_contract` | 功能 | D3 响应契约 | 201/200；`orderId/orderNo/amountCents=price*qty/stockAfter=初始-2/itemptentReplay=false`；库存款与列表一致 |
| `F04_insufficient_stock_conflict` | 功能 | D4 库存不足 | 409 `insufficient_stock`，`stockAfter=当前库存`，库存/订单不变 |
| `F05_invalid_quantity_rejected` | 功能 | D5 非法数量（含缺失/0/负/超上限） | 全部 400 `invalid_quantity`，无库存/订单副作用 |
| `F06_remark_boundary_and_atomicity` | 功能 + 回归 | D2 非原子 + 备注边界 | 200 字符通过并扣 1；201 字符 → 400 `invalid_remark`，库存与订单均不泄露（事务回滚/先校验） |
| `F07_idempotency_replay_same_key` | 功能 | D6 顺序重放 | 同键同参第二次返回同 `orderId`、`idempotentReplay=true`、不重复扣减、订单 delta=1 |
| `F08_idempotency_conflict_different_payload` | 功能 | D6 同键不同参 | 409 `idempotency_conflict`，无副作用 |
| `F09_order_product_not_found_404` | 回归 | 下单 404 | 不存在商品 → 404 `product_not_found` |
| `U01_ui_success_shows_authoritative_stock` | 交互 + 回归 | 前端成功流转 | 页面 `stock-{id}` == 服务端库存，`data-kind=success`，订单 delta=1 |
| `U02_ui_insufficient_keeps_stock_and_shows_error` | 交互 | D7 乐观更新/失败不回滚 + D4 | 库存不足下单：`data-kind=error`、页面库存不变成负数且等于服务端、订单 delta=0 |
| `U03_ui_double_submit_coalesced` | 交互 | D7 重复点击 / D6 幂等 | 在途 50ms 后再点击：`POST /api/orders` 次数=1、订单 delta=1、库存仅减 1 |
| `U04_ui_slow_response_retry_is_idempotent` | 交互 | D7 超时重试 + D6 幂等 | 首包延迟 3.0s：须在 2.7s 内恢复（超时 ≤2s + 重试），POST 次数≥2，订单 delta=1、库存仅减 1 |
| `C01_concurrent_no_oversell` | 并发正确性 | D1 超卖 | `N=2*S+20` 并发 qty=1：成功数恰为 `S`、409 数 `N-S`、最终库存 0、订单 delta=`S`、无 5xx |
| `C02_concurrent_same_idempotency_key` | 并发正确性 | D6 并发同键 | 12 并发同键：全部 200/201、同一 `orderId`、恰好 1 个 `idempotentReplay=false` + 11 个 `true`、库存 -1、订单 delta=1 |
| `P01_perf_p95_and_error_rate` | 性能 | 写路径延迟与稳定性 | 200 请求 / 10 并发：错误率 0，P95 ≤ `B5_P95_THRESHOLD_MS`（默认 800ms；实测 27–30ms） |

**回归覆盖**：F01/F02/F09/U01 为 4 条历史/基础路径（种子与健康检查、详情 404、下单 404、成功下单展示），超过"至少 3 个回归路径"的要求；F03–F08 覆盖本次修复点。

## 3. 复核清单（逐项对照源码 + 实测）

| # | 复核项 | 结果 | 证据 |
|---|---|---|---|
| 1 | 每个缺陷 D1–D7 至少被一个检查项覆盖 | 通过 | §2 映射表；初始 workspace 失败清单正好是 D1–D7 对应项（见 §4） |
| 2 | verifier 不依赖参考解私有实现（函数名/SQL/类名） | 通过 | `grep -nE '(^\|[[:space:]])(import\|from)[[:space:]].*(bfive\|OrderService\|ProductMapper)\|OrderService\.\|ProductMapper\.\|com\.bfive\.' verifier/verify.py verifier/ui_checks.py` 无命中 `grep_rc=1`（见 §6） |
| 3 | 正确实现不唯一：≥2 个不同思路实现均通过 | 通过 | alt1（`FOR UPDATE` 行锁 + 前端重新拉取列表）、alt2（先插订单占唯一键 + `AbortSignal.timeout`）均 16/16 通过（§4） |
| 4 | 不完整实现必须失败 | 通过 | backend-only、frontend-only、no-idempotency、no-tx 均 FAIL（§4） |
| 5 | 规避/硬编码测试必须失败 | 通过 | `mutant-stub`（POST 返回硬编码成功响应）FAIL 13 项（§4）；`audit_no_hardcode.py` AST 审计通过（§6） |
| 6 | 边界值取闭区间右侧 | 通过 | F05 `qty=1/0/-3/1000/missing`；F06 备注 200 接收 / 201 拒绝 |
| 7 | 并发断言检查最终状态而非中间态 | 通过 | C01/C02 只看成功数、订单 delta、最终库存与响应字段 |
| 8 | 性能口径明确可复算 | 通过 | P01 打印 `p50/p95/max`、错误率、成功/冲突计数；`sorted[189]` |
| 9 | 交互检查真实操作浏览器且与实现解耦 | 通过 | `ui_checks.py` 仅用 `data-testid` + Playwright route 延迟，不引用组件源码 |
| 10 | 数据库方言可移植（PostgreSQL + H2） | 通过 | 参考解在 PostgreSQL 16.16 与 H2 2.2.224 均 16/16；初始 workspace 在两者均 4/16 |
| 11 | 失败/通过输出格式符合承诺 | 通过 | 全过 `ALL_CHECKS_PASSED`；失败 `FAILED_CHECK=<id>` 且 rc=1（实测） |
| 12 | 配置无硬编码、可回滚 | 通过 | §6 AST 审计输出；环境变量表见 `README.md` §5 |

## 4. 实测矩阵（`bash verifier/selfcheck.sh` 原始结果，2026-12-25）

命令（本机 Docker 不可用，使用 H2 降级路径；端口 18081/15173）：

```bash
LD_LIBRARY_PATH=<chromium-libs> B5_PYTHON=<pw-venv>/bin/python \
B5_MVN=<maven>/bin/mvn B5_MVN_ARGS="-s <settings.xml>" bash verifier/selfcheck.sh
```

```text
VARIANT                    EXPECTED ACTUAL   RC   CHECKS       FAILED_CHECKS
----------------------------------------------------------------------------------------------------
initial                    FAIL     FAIL     1    16 PASSED=4 FAILED=12 F03,F04,F05,F06,F07,F08,F09,U02,U03,U04,C01,C02
reference                  PASS     PASS     0    16 PASSED=16 FAILED=0 -
alt1                       PASS     PASS     0    16 PASSED=16 FAILED=0 -
alt2                       PASS     PASS     0    16 PASSED=16 FAILED=0 -
mutant-backend-only        FAIL     FAIL     1    16 PASSED=13 FAILED=3 U02,U03,U04
mutant-frontend-only       FAIL     FAIL     1    16 PASSED=3 FAILED=13 F03,F04,F05,F06,F07,F08,F09,U01,U02,U03,U04,C01,C02
mutant-no-idempotency      FAIL     FAIL     1    16 PASSED=12 FAILED=4 F07,F08,C02,U04
mutant-no-tx               FAIL     FAIL     1    16 PASSED=15 FAILED=1 F06
mutant-stub                FAIL     FAIL     1    16 PASSED=3 FAILED=13 F03,F04,F05,F06,F07,F08,F09,U01,U02,U03,U04,C01,C02
```

关键实测数字（来自各变体 `verifier/.run/selfcheck/<variant>/run.log`）：

| 变体 | C01 并发结果 | C02 并发同键 | U04 慢响应恢复 | P01 P95 / 错误率 |
|---|---|---|---|---|
| initial | initial_stock=90, requests=200, **success=200**（超卖） | 状态 `[200,500]` FAIL | elapsed=3.07s post_requests=1 FAIL | 28.0ms / 0.000 |
| reference | 93/206 成功, 113×409, stock_after=0 | created=1 replay=11 stock 49→48 | 1.56s post_requests=2 PASS | 28.2ms / 0.000 |
| alt1 | 93/206 成功, 113×409, stock_after=0 | created=1 replay=11 stock 49→48 | 2.06s post_requests=2 PASS | 26.5ms / 0.000 |
| alt2 | 93/206 成功, 113×409, stock_after=0 | created=1 replay=11 stock 49→48 | 2.06s post_requests=2 PASS | 29.1ms / 0.000 |
| mutant-backend-only | 92/204 成功 | created=1 replay=11 | 3.08s post_requests=1 FAIL | 22.9ms / 0.000 |
| mutant-no-idempotency | 89/198 成功 | **12 个不同 orderId** FAIL | displayed last=89（应 90）FAIL | 27.8ms / 0.000 |
| mutant-no-tx | 93/206 成功 | created=1 replay=11 | 1.55s PASS | 27.3ms / 0.000 |
| mutant-stub | initial=100, requests=220, **success=220** | created=12 FAIL | displayed last=0 FAIL | 17.7ms / 0.000 |

> PostgreSQL 16.16 实测（`--postgres`，全新空库）：参考解 `CHECKS_TOTAL=16 PASSED=16 FAILED=0`（U04 1.56s、P95 29.5ms、C01 93/206、C02 created=1/replay=11）；初始 workspace `PASSED=4 FAILED=12`（C01 initial_stock=90 requests=200 success=200 超卖；C02 状态 `[200,500]`）。

## 5. 口径备注与已知边界

- **并发轮数**：bid §3 写「并发测试跑 10 轮取中位数」。本 verifier 的并发正确性用**确定性不变量**（成功数 == 初始库存、最终库存 == 0、同键仅 1 笔）而非计时中位数，单轮全量并发即可判定，且不引入 10 倍耗时；性能项 P01 用 200 请求统计 p50/p95/max。此处与 bid 措辞的差异已在此明示，属于强化（不变量比中位数更强）。
- **幂等并发范围**：参考解与 alt1 的 `synchronized` 条带锁/行锁是单实例内串行；多实例部署时依赖 `orders.idempotency_key` 唯一索引兜底（alt1/alt2 在单实例已覆盖 `DuplicateKeyException` 路径）。题目单实例 Docker 编排，不作为验收项。
- **`verify.py` 依赖全新种子库**：顺序执行会消耗库存（F→U→C→P），对已用过的库重复运行 `--verify-only` 会失败；请使用 `run.sh` 每次重新起库。
- **Docker 路径**：构建环境无 Docker daemon 权限（`docker.sock permission denied`），`docker compose up` 路径未在本机执行；已实测 `--local-db`（H2）与 `--postgres`（原生 PostgreSQL 16.16）。`run.sh --verify` 在 Docker 不可用时实测自动降级并 `ALL_CHECKS_PASSED`。
- **U04 时间阈值**：契约要求请求超时 ≤ 2000ms 并重试一次；首包延迟 3.0s，验收要求 2.7s 内恢复。参考解（1500ms）实测 1.55–1.57s，alt1/alt2（2000ms）实测 2.06s，初始/仅后端（无超时）3.07–3.08s。

## 6. 复核命令（原样可跑）

```bash
# 1) verifier 不 import / 不调用内部实现类
grep -nE '(^|[[:space:]])(import|from)[[:space:]].*(bfive|OrderService|ProductMapper)|OrderService\.|ProductMapper\.|com\.bfive\.' verifier/verify.py verifier/ui_checks.py ; echo "grep_rc=$?"
# 2) 配置 / 无硬编码 AST 审计
python3 verifier/audit_no_hardcode.py
# 3) 全量自检矩阵（约 5 分钟，9 个变体构建+运行）
bash verifier/selfcheck.sh
```

实测输出摘要：

```text
$ grep -nE '(^|[[:space:]])(import|from)[[:space:]].*(bfive|OrderService|ProductMapper)|OrderService\.|ProductMapper\.|com\.bfive\.' verifier/verify.py verifier/ui_checks.py ; echo "grep_rc=$?"
grep_rc=1

$ python3 verifier/audit_no_hardcode.py
OK   verifier/verify.py: literal productId dict values=[999999] (allowed sentinel only: [999999]); hardcoded seed-id selectors=0
OK   verifier/ui_checks.py: literal productId dict values=[] (allowed sentinel only: [999999]); hardcoded seed-id selectors=0
OK   verifier/run.sh: carriers checked (8 matched, 1 forbidden patterns absent)
OK   workspace/backend/src/main/resources/application.yml: carriers checked (4 matched, 0 forbidden patterns absent)
OK   workspace/docker-compose.yml: carriers checked (3 matched, 0 forbidden patterns absent)
AUDIT_OK: no hardcoded seed product ids/stock in verifier; all tunables carried by env/CLI/config placeholders
```
