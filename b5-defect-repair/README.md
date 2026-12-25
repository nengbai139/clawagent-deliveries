# B5 订单中心 · Vue + Spring Boot 缺陷修复题（困难）

一道完整的前后端分离缺陷修复题：**任务说明**（`task/brief.md`）、**初始 workspace**（`workspace/`，含 D1–D7 缺陷与虚构种子数据）、**参考解**（`solution/`，参考解 + 2 个不同思路备选解）、**verifier**（`verifier/`，16 项黑盒检查：功能/回归 F01–F09、浏览器交互 U01–U04、并发 C01–C02、性能 P01）。

## 1. 目录结构

```text
b5-defect-repair/
├── README.md                本文件（场景、启动、缺陷范围、验收入口）
├── LICENSE.md               逐文件来源、许可证、允许改写/训练标注
├── task/
│   └── brief.md             任务说明（含完整 HTTP 契约与 data-testid 契约）
├── workspace/
│   ├── docker-compose.yml   PostgreSQL 15 + 后端 8080 + 前端 5173（+ 可选 verifier 容器）
│   ├── backend/             Spring Boot 3.2.5 + MyBatis-Plus 3.5.5 + Flyway（含缺陷）
│   └── frontend/            Vue 3.4 + Vite 5 + TypeScript（含缺陷）
├── solution/
│   ├── backend.patch / frontend.patch          参考解统一 diff
│   ├── backend.patch.md / frontend.patch.md    修复说明 + 关键代码
│   ├── apply.sh                                 覆盖 reference / alt1 / alt2 / mutant-*
│   ├── variants/                                各变体完整文件（含 MANIFEST 组合规则）
│   └── alt/alt1.patch / alt2.patch              两个不同思路备选解
└── verifier/
    ├── run.sh               启动环境并执行 verify.py（docker 优先，自动降级 --local-db）
    ├── verify.py            黑盒检查 F/C/P 组（纯标准库 HTTP）
    ├── ui_checks.py         Playwright/Chromium 交互检查 U 组
    ├── selfcheck.sh         变异/备选解矩阵（证明标准 4）
    ├── audit_no_hardcode.py 配置载体/无硬编码 AST 审计
    ├── REVIEW.md            独立设计复核清单与实测矩阵
    ├── requirements.txt     playwright==1.66.1
    └── Dockerfile           docker profile "verify" 的 verifier 容器
```

## 2. 技术栈与版本

| 层 | 题面约定（bid） | 本机实际验证 | 说明 |
|---|---|---|---|
| 后端语言/框架 | Java 17 / Spring Boot 3.2 | JDK 21.0.7 编译（`--release 17`），Spring Boot 3.2.5 | `maven.compiler.release = 17` |
| ORM / 迁移 | MyBatis-Plus 3.5 / Flyway | MyBatis-Plus 3.5.5，Flyway 9.22.3 | `V1__schema.sql` + `V2__seed_data.sql` |
| 数据库 | PostgreSQL 15 | PostgreSQL 16.16 本机实测 + H2 2.2.224 内存降级实测 | compose 使用 `postgres:15-alpine`；Flyway 9.22 对 PG16 仅打印升级建议 |
| 前端 | Node 18 / Vue 3.4 / Vite 5 | Node 26.13.1 + npm 11.20.0；Vue 3.4.27，Vite 5.4.21，TS 5.x | Docker 构建用 `node:18-alpine` |
| 构建 | Maven 3.9 | Apache Maven 3.9.9 | `run.sh` 依次找 `B5_MVN` → `mvn` → `backend/mvnw` |
| verifier | Python 3.11+ | Python 3.12.3，Playwright 1.66.1，Chromium Headless Shell 161 | 仅用标准库 + playwright |

## 3. 快速开始

### 3.1 一条命令验证（默认入口）

```bash
cd verifier
bash run.sh --verify
```

- Docker 可用时：`docker compose up -d --build`（PostgreSQL 15 + 后端 8080 + 前端 5173）→ 等待健康检查 → 运行 `verify.py`（宿主机无 Playwright 时自动改用 compose 的 `verifier` 服务）→ 默认结束时 `docker compose down -v`（加 `--keep` 保留）。
- Docker 不可用时：打印 `docker daemon unavailable -> falling back to --local-db` 并自动降级到本机 H2 + Vite 路径（3.2）。

### 3.2 本机降级路径（`--local-db`，已实测）

前置：Java 17+、Maven 3.9+、Node 18+、Python 3.11+ + Playwright/Chromium：

```bash
python3 -m pip install -r verifier/requirements.txt
python3 -m playwright install --with-deps chromium
cd verifier && bash run.sh --local-db
```

流程：`mvn -DskipTests package` → `java -jar backend/target/b5-order-backend-1.0.0.jar --spring.profiles.active=h2 --server.port=8080` → `npm run dev -- --port 5173` → `verify.py`。
默认端口 **后端 8080 / 前端 5173**；若被占用用环境变量改（见 §5）：

```bash
B5_SERVER_PORT=18081 B5_FRONTEND_PORT=15173 bash run.sh --local-db
```

### 3.3 本机 PostgreSQL 路径（`--postgres`，已实测）

```bash
createdb b5_order_verify   # 必须是【全新空库】，Flyway 会自动建表并写入种子
B5_DB_URL="jdbc:postgresql://127.0.0.1:5432/b5_order_verify" \
B5_DB_USER=postgres B5_DB_PASSWORD="" \
B5_SERVER_PORT=18081 B5_FRONTEND_PORT=15173 \
bash verifier/run.sh --postgres
```

### 3.4 对已有实例验证（`--verify-only`）

```bash
B5_API_URL=http://127.0.0.1:8080 B5_FRONTEND_URL=http://127.0.0.1:5173 bash verifier/run.sh --verify-only
```

> 注意：`verify.py` 假设数据库为刚迁移完的种子状态（`run.sh` 每次都起全新库）。对已使用过的库重跑会因库存已被消耗而失败。

### 3.5 替换参考解 / 运行自检矩阵

```bash
# 在 workspace 副本上应用参考解（不要污染初始 workspace；或应用后 git checkout 恢复）
cp -R workspace /tmp/ws-ref && bash solution/apply.sh reference /tmp/ws-ref
B5_WORKSPACE=/tmp/ws-ref B5_SERVER_PORT=18081 B5_FRONTEND_PORT=15173 bash verifier/run.sh --local-db

# 变异/备选解矩阵（reference/alt1/alt2 必须 PASS，initial/5 个变异体必须 FAIL）
bash verifier/selfcheck.sh
```

## 4. 接口契约与缺陷范围

完整契约见 `task/brief.md`。缺陷定位：

| 缺陷 | 位置 | 初始行为 → 修复后行为 |
|---|---|---|
| D1 并发超卖 | `backend/.../service/OrderService.java` + `mapper/ProductMapper.java` | 读-改-写 `setStock(stock - qty)`，并发成功数 > 库存 → 条件 `UPDATE ... WHERE stock >= ?`，成功数 == 初始库存 |
| D2 非原子 | `OrderService.java` | 无事务，remark 201 → 500 且库存已扣 → `TransactionTemplate` 包裹扣库存+插订单，校验先行 |
| D3 响应缺字段/状态码 | `controller/OrderController.java` | 一律 200 且无 `stockAfter/amountCents/idempotentReplay` → 201/200 + 完整字段 |
| D4 库存不足 | `OrderService.java` | `200 {"status":"REJECTED"}` → `409 {"code":"insufficient_stock","stockAfter":...}` |
| D5 非法数量 | `OrderService.java` | `qty=0` 建 0 件单、`qty=-3` 加库存 → `400 invalid_quantity` |
| D6 幂等缺失 | `OrderController.java` / `OrderService.java` | 忽略 `Idempotency-Key`，重复提交重复扣库存 → 同键同参重放、不同参 409、并发同键仅 1 笔 |
| D7 前端乐观更新/重复提交 | `frontend/src/api/order.ts`、`components/OrderPanel.vue`、`App.vue` | 立即扣页面库存且失败不回滚、无幂等键/超时/重试、可连点 → 等响应取 `stockAfter`、幂等键 + 1500ms 超时重试、在途守卫 |

前端 `data-testid` 契约（`product-row-{id}`、`stock-{id}`、`select-{id}`、`qty-input`、`submit-btn`、`order-message` 的 `data-kind`）必须保留。

## 5. 配置载体、生效方式与回滚（无硬编码业务参数）

| 参数 | 载体 | 默认值 | 生效方式 | 回滚值 |
|---|---|---|---|---|
| 后端端口 | 环境变量 `B5_SERVER_PORT`（`application.yml` 读取） | `8080` | 启动后端前设置；改后重启 | `8080` |
| PostgreSQL 连接 | `B5_DB_URL` / `B5_DB_USER` / `B5_DB_PASSWORD` | 本地 compose 演示值（虚构） | 启动后端前设置 | `jdbc:postgresql://localhost:5432/b5_order` / `b5` / `b5pass` |
| H2 连接 | `B5_H2_URL`（`application-h2.yml`） | `jdbc:h2:mem:b5order;MODE=PostgreSQL;...` | `--spring.profiles.active=h2` | 同默认 |
| 前端端口 | `B5_FRONTEND_PORT`（run.sh 传给 vite `--port`） | `5173` | 启动前端前设置 | `5173` |
| 前端 API 代理目标 | `VITE_API_TARGET`（`vite.config.ts` 读取；run.sh 自动设置） | `http://127.0.0.1:8080` | 启动 Vite 时生效 | `http://127.0.0.1:8080` |
| verifier P95 阈值 | 环境变量 `B5_P95_THRESHOLD_MS`（`verify.py`） | `800` | 运行 `verify.py` 时生效 | `800` |
| verifier 目标地址 | `B5_API_URL` / `B5_FRONTEND_URL` 或 `--api-url/--frontend-url` | `http://127.0.0.1:8080` / `:5173` | 运行 `verify.py` 时生效 | 同上 |
| 运行日志目录 | `B5_LOG_DIR` | `verifier/.run` | 运行 run.sh 时生效 | `verifier/.run` |
| Maven / Python | `B5_MVN` / `B5_MVN_ARGS` / `B5_PYTHON` | `mvn`（或 `mvnw`）/ 空 / `python3` | 运行 run.sh 时生效 | 同上 |
| 自检端口 | `B5_SELFCHECK_API_PORT` / `B5_SELFCHECK_FRONTEND_PORT` | `18081` / `15173` | 运行 selfcheck.sh 时生效 | 同上 |

- **无硬编码**：连接串、端口、阈值、地址全部走环境变量/CLI；`verifier/verify.py` 与 `ui_checks.py` 不硬编码商品 id 或库存值，全部通过 `GET /api/products` 动态读取（见 `docs/orders/18771.md` §5 的 AST/扫描输出）。接口契约常量（`quantity∈[1,999]`、`remark≤200`、`Idempotency-Key≤64`、请求超时 ≤2000ms）属于题面契约，明示于 `task/brief.md`。
- **回滚**：环境变量不设即回默认值；workspace 受 git 跟踪，执行 `git checkout -- b5-defect-repair/workspace` 即可回到初始缺陷版本；替换参考解只在副本上进行。
- **数据库初始化**：后端启动时 Flyway 自动执行 `V1__schema.sql`、`V2__seed_data.sql`（空库实测 `Successfully applied 2 migrations ... now at version v2`）。

## 6. 验收入口

```bash
cd verifier && bash run.sh --verify
```

- 全过：打印 `ALL_CHECKS_PASSED`，退出码 0。
- 失败：打印 `FAILED_CHECK=<case_id>`（可多条），退出码 1。
- 16 项检查与缺陷/回归路径的对应、独立复核清单、变异矩阵实测结果见 `verifier/REVIEW.md`。

实测摘要（本机，2026-12-25，详见 `docs/orders/18771.md`）：参考解在 H2 与 PostgreSQL 16.16 上均 `CHECKS_TOTAL=16 PASSED=16 FAILED=0`；初始 workspace 在 H2 与 PostgreSQL 上均 `PASSED=4 FAILED=12`（含并发 `success=200 > initial_stock=90` 超卖与 `post_requests` 重复提交）；`selfcheck.sh` 9 个变体全部符合预期（reference/alt1/alt2 PASS；initial + 5 变异体 FAIL）。
