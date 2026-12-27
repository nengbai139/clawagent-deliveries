# 会员续费 · Vue 3 + Spring Boot 3 缺陷修复题（困难）

## 场景

会员续费页 + 续费接口：初始 workspace 可独立启动，但存在三组缺陷——
后端续费四步没有事务边界（失败后残留订单/记录）、并发续费无行级锁丢更新、
前端把 409/422 错误映射成成功且不回写版本号。参考解修复后 verifier 全绿。

## 目录树

```text
workspace/
├── README.md                 # 本文件：场景 / 启动 / 缺陷 / 四件套索引
├── LICENSE                   # MIT + 逐文件来源与授权说明 + 虚构数据声明
├── docker-compose.yml        # postgres:15-alpine（db=b5_renewal, user=b5/b5pass）
├── task/brief.md             # 任务说明：缺陷描述、复现步骤、契约、约束、三轮反馈演进
├── initial/                  # 初始 workspace（含缺陷）
│   ├── backend/              # Spring Boot 3.2.5 + JPA + Flyway + PG/H2
│   │   ├── pom.xml
│   │   ├── src/main/java/com/b5/renewal/...
│   │   ├── src/main/resources/application.yml / application-h2.yml
│   │   ├── src/main/resources/db/migration/V1__init.sql / V2__seed.sql
│   │   ├── src/main/resources/db/rollback/V1__init__down.sql / V2__seed__down.sql
│   │   └── src/test/java/com/b5/renewal/...（冒烟 + 迁移回滚）
│   └── frontend/             # Vue 3.4 + Vite 5（RenewalPage.vue）
├── reference/                # 参考解（同构；只改 RenewalService.java 与 RenewalPage.vue）
└── verifier/                 # pytest + Playwright 黑盒验收
    ├── requirements.txt
    ├── conftest.py / harness.py / helpers.py
    ├── test_renewal_functional.py
    ├── test_renewal_concurrency.py
    ├── test_migrations.py
    ├── test_no_bypass.py
    ├── test_reference_parity.py
    ├── mutants/              # 负向变异体（lock_no_tx、stub）
    ├── alt_impl/             # 独立等价正确实现
    ├── audit_no_hardcode.py  # 配置载体/无硬编码审计
    ├── REVIEW.md             # 独立设计复核清单
    └── CASES.md              # 用例表（用例/前置/操作/预期/实际）
```

## 快速开始

版本基线：JDK 17+（实测 OpenJDK 21.0.7，`release 17`）、Maven 3.9+、Node 18+ / npm 9+、
Python 3.11+、PostgreSQL 15+（实测 16.16）；无 PostgreSQL 时可走 H2 2.2 同构替身。
默认端口：后端 **8080**，前端 **5173**，PostgreSQL **5432**（均可用环境变量覆盖）。

```bash
# 0) verifier 依赖（只需一次）
python3 -m pip install -r workspace/verifier/requirements.txt
python3 -m playwright install chromium

# 1) 起 PostgreSQL（可选；不启用时 verifier 默认走 H2）
docker compose -f workspace/docker-compose.yml up -d postgres

# 2) 验证参考解（默认 B5_WORKSPACE=../reference）→ 应全绿
cd workspace/verifier && pytest -q --tb=short --browser=chromium

# 3) 验证初始 workspace → 应判红
B5_WORKSPACE=../initial pytest -q --tb=short --browser=chromium

# 4) 验证真实 PostgreSQL 路径（全新空库）
#    B5_DB_URL=jdbc:postgresql://127.0.0.1:5432/b5_renewal \\
#    B5_DB_USER=b5 B5_DB_PASSWORD=b5pass \\
#    B5_PG_ADMIN_URL=postgresql://b5:b5pass@127.0.0.1:5432/postgres \\
#    B5_WORKSPACE=../reference pytest -q --tb=short --browser=chromium

# 5) 无硬编码 / 配置载体审计
python3 workspace/verifier/audit_no_hardcode.py
```

手工启动（评审复核用）：

```bash
# 后端（PostgreSQL；若用 H2 加 --spring.profiles.active=h2）
cd workspace/reference/backend && mvn -q -DskipTests package
B5_SERVER_PORT=8080 B5_DB_URL=jdbc:postgresql://127.0.0.1:5432/b5_renewal \
B5_DB_USER=b5 B5_DB_PASSWORD=b5pass java -jar target/b5-renewal-backend-1.0.0.jar
curl -s http://127.0.0.1:8080/api/health   # {"status":"UP","service":"b5-renewal-backend"}

# 前端
cd ../frontend && npm ci
VITE_API_TARGET=http://127.0.0.1:8080 VITE_PORT=5173 npm run dev  # http://127.0.0.1:5173
```

## 缺陷现象（初始 workspace）

| 编号 | 层 | 现象 |
|---|---|---|
| D1 | 后端事务 | `RenewalService.renew` 四步无 `@Transactional`，冻结会员在写订单/记录后才校验，失败留下脏数据 |
| D2 | 后端并发 | 读取会员不加行级锁，同一会员并发续费互相覆盖 `expires_at`/`version`（丢更新） |
| D3 | 前端错误映射 | 只判断 `body.error`（后端错误体是 `{code,message}`）⇒ 409/422 显示成成功 |
| D4 | 页面联动 | 成功后不回写到期时间/版本号、不刷新续费记录 ⇒ 第二次续费携带旧版本号被 409 拒绝 |

## 四件套索引

| # | 交付物 | 路径 |
|---|---|---|
| 1 | 任务说明 | `workspace/task/brief.md` |
| 2 | 初始 workspace | `workspace/initial/` |
| 3 | 参考解 | `workspace/reference/` |
| 4 | Verifier | `workspace/verifier/`（入口见上，用例表 `CASES.md`，复核 `REVIEW.md`） |
| 5 | 来源与授权 | `workspace/LICENSE` |

## 配置载体与回滚值

| 参数 | 载体 | 默认/回滚值 | 生效方式 |
|---|---|---|---|
| 后端端口 | `application.yml`：`${B5_SERVER_PORT:8080}` | `8080` | 启动前环境变量或 `--server.port` |
| 数据库连接 | `application.yml`：`B5_DB_URL` / `B5_DB_USER` / `B5_DB_PASSWORD` | `jdbc:postgresql://127.0.0.1:5432/b5_renewal` / `b5` / `b5pass` | 启动前环境变量 |
| H2 替身连接 | `application-h2.yml`：`B5_H2_URL` | `jdbc:h2:mem:b5renewal;MODE=PostgreSQL;DATABASE_TO_LOWER=TRUE;DB_CLOSE_DELAY=-1` | `--spring.profiles.active=h2` |
| 续费天数 | `application.yml`：`${B5_RENEWAL_DAYS:30}` → `@Value("${app.renewal-days:30}")` | `30` | 启动前环境变量 |
| 前端 API 目标 / 端口 | `vite.config.js`：`VITE_API_TARGET` / `VITE_PORT` | `http://127.0.0.1:8080` / `5173` | 启动前环境变量 |
| verifier 工作目录 / 阈值 | `harness.py`：`B5_WORKSPACE` / `B5_P95_THRESHOLD_MS` / `B5_ERROR_RATE_MAX` / `B5_CONCURRENCY_N` / `B5_CONCURRENCY_ROUNDS` / `B5_RENEWAL_DAYS` | `../reference` / `2000` / `0.0` / `10` / `5` / `30` | 运行时环境变量 |
| verifier 数据库模式 | `B5_DB_MODE`（`h2` 或 `postgres`；设置 `B5_DB_URL` 且未显式指定时自动 `postgres`） | `h2` | 运行时环境变量 |
| verifier 工具/依赖路径（可选） | `harness.py`：`B5_MAVEN` / `B5_MAVEN_REPO` / `B5_JAVA` / `B5_NPM` / `B5_NODE_MODULES` / `B5_PG_ADMIN_URL` | 自动探测 `mvn`/`java`/`npm` / 不指定 / 自动 `npm ci` / 跳过 PostgreSQL 迁移专测 | 运行时环境变量 |
