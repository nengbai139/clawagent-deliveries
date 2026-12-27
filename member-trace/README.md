# member-trace · Vue + Spring Boot 功能开发题

**场景**：会员管理「会籍状态流转与操作审计追溯」。交付一道完整的功能开发题，包含
**任务说明、初始 workspace、参考解、独立 verifier** 四部分；数据全部虚构，可离线复现（自动采用 H2 兜底）。

## 1. 目录结构

```text
member-trace/
├── README.md                       # 本文件：题目说明、启动命令、验证入口、来源授权表
├── SOURCES.md                      # 来源与授权说明（逐文件/逐依赖）
├── LICENSE                         # 原创代码 MIT 许可证
├── requirements/brief.md           # 需求、字段口径、API 契约、状态机、并发与判定口径（唯一口径来源）
├── workspace/                      # 初始 workspace（可编译启动，核心逻辑 TODO）
│   ├── README.md
│   ├── backend/                    # Spring Boot 3.2 骨架 + Flyway V1 迁移 + 种子数据
│   └── frontend/                   # Vue 3 + Vite + axios 骨架
├── solution/                       # 参考解
│   ├── backend/                    # 完整后端：行锁、幂等、状态机、同事务审计、统一响应与异常
│   └── frontend/                   # 完整 Vue 页面：列表/筛选/日志/流转表单/错误提示
└── verifier/                       # 独立 verifier
    ├── scripts/run_all.py          # 四类评分项 + 汇总（纯 Python 3.11+ 标准库）
    ├── java/SchemaProbe.java       # 独立迁移探针（JDBC 元数据，不依赖参考解代码）
    ├── frontend_probe.mjs          # 前端状态机工具与 API 绑定探针
    ├── expected_schema.json        # 期望表结构
    ├── fixtures/defects/           # 两套故意缺陷样例（硬编码 / 漏审计+去唯一约束）
    ├── fixtures/variants/          # 不同正确实现变体（alt_correct，覆盖参考解后必须全通过）
    └── results/                    # 实测原始输出（workspace 启动、verifier 两次全量运行、缺陷明细、报告 JSON）
```

需求细节与字段口径见 [`requirements/brief.md`](requirements/brief.md)。

## 2. 环境与版本

| 组件 | 版本（本仓库验证环境） | 要求 |
|---|---|---|
| JDK | OpenJDK 21.0.7（`--release 17`） | JDK 17+ |
| Maven | Apache Maven 3.9.9 | Maven 3.9+ |
| Spring Boot | 3.2.5（含 Flyway 9.22.3、H2 2.2.224） | 由 pom 锁定 |
| MySQL Connector/J | 8.3.0（由 Spring Boot BOM 管理） | MySQL 8.0 可选 |
| Node / npm | Node 26.13.1 / npm 11.20.0 | Node 18+ |
| Vue / Vite / axios | Vue 3.4.x / Vite 5.4.x / axios 1.7.x | 由 package-lock 锁定 |
| Python | 3.12.3 | Python 3.11+（verifier 仅用标准库） |
| 平台 | Linux aarch64 | 任意可跑上述工具链的系统 |

## 3. 快速开始（参考解）

### 3.1 后端（默认 H2，无需外部服务；端口 8080）

```bash
cd solution/backend
mvn -q -DskipTests package
java -jar target/member-trace-backend-0.0.1-SNAPSHOT.jar
# 健康检查：curl http://127.0.0.1:8080/api/health
```

### 3.2 后端（MySQL 8.0）

先在 MySQL 准备空库（例如 `member_trace`），再通过环境变量注入连接（无需改代码）：

```bash
export APP_DB_URL='jdbc:mysql://localhost:3306/member_trace?useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=UTC&characterEncoding=utf8'
export APP_DB_USERNAME='root'
export APP_DB_PASSWORD='<你的密码>'
export SERVER_PORT=8080
java -jar target/member-trace-backend-0.0.1-SNAPSHOT.jar
```

启动时 Flyway 自动执行 `classpath:db/migration/V1__init.sql`。配置载体、默认值与回滚值见 §6。

### 3.3 前端（端口 5173，`/api` 代理到 `http://localhost:8080`）

```bash
cd solution/frontend
npm ci
npm run dev        # http://127.0.0.1:5173
npm run build      # 产出 dist/
```

### 3.4 初始 workspace

```bash
cd workspace/backend && mvn -q -DskipTests package
java -jar target/member-trace-backend-0.0.1-SNAPSHOT.jar   # /api/health 正常，/api/membership/* 返回 501
cd ../frontend && npm ci && npm run build
```

### 3.5 参考解单元测试

```bash
cd solution/backend && mvn -q test
```

## 4. 独立 verifier

```bash
cd verifier

# H2 兜底路径（无需 MySQL，推荐先跑）
python3 scripts/run_all.py

# 评审环境有 MySQL 8.0 时（重置 member_trace 库后完整跑四类评分项）
python3 scripts/run_all.py --db mysql://root@localhost:3306/member_trace
```

- 首次运行会自动构建 `solution/backend`；前端 `node_modules` 不存在时自动 `npm ci`。
- MySQL 模式下 verifier 会**重置目标库**（`DROP/CREATE DATABASE member_trace`）并另建
  `member_trace_migration_check` 做空库迁移检查；请求用户具备建库删库权限（如 root）。
- 可选参数：`--only functional,concurrency,migration,regression`、`--skip-build`、
  `--port <N>`（默认 0 = 自动空闲端口；应用默认端口仍为 8080）、`--h2-jar`、`--mysql-jar`、
  `--report <file.json>`（写出完整检查明细、失败列表与环境版本）。
- JDBC 驱动 jar 默认从 `~/.m2/repository` 查找（先构建一次即可下载），也可用
  `H2_JAR` / `MYSQL_JDBC_JAR` / `M2_REPO` 指定。

### 4.1 四类评分项

| # | 类别 | 检查内容 | 独立判据 |
|---|---|---|---|
| 1 | `functional` | 启动参考解 → 真实 HTTP 调 `/api/health`、列表/过滤、日志、合法流转、幂等重放、状态不匹配、非法流转、入参校验、404、二次流转与日志升序；对两表做断言 | 全量断言通过；`GET /records` 3 轮×50 请求，P95（升序第48位）≤ 300ms，错误率 0；前端 `npm run build` 成功且联动探针通过 |
| 2 | `concurrency` | 同一会籍并发冲突流转：轮 A 2 路（ACTIVE→FROZEN vs CANCELLED），轮 B 8 路争抢 FROZEN | 恰好 1 个 200、其余 409、无 5xx；最终状态=成功请求目标；日志仅新增 1 条 |
| 3 | `migration` | 空库执行 `V1__init.sql`，独立 JDBC 探针读取元数据 | 表/列/类型/可空/主键/唯一约束/外键/种子行数与 `expected_schema.json` 完全一致；H2 必跑，MySQL 模式额外跑 MySQL 空库 |
| 4 | `regression` | 注入两套缺陷样例并重建重跑（`defect_hardcoded`：硬编码返回；`defect_no_audit_no_unique`：漏写审计日志+去唯一约束）；再注入不同正确实现变体 `alt_correct`（后端 `NamedParameterJdbcTemplate` + 条件更新、前端查找表/URL 拼装）覆盖参考解重跑 | 两套缺陷均被 verifier 判失败且失败类别符合 manifest 预期；`alt_correct` 的功能/并发/迁移/前端探针全部通过 |

实测原始输出保存在 `verifier/results/`（`verifier_h2_run1.log`、`verifier_h2_run2.log`、
`workspace_startup.log`、`solution_unit_tests.log`、`regression_details.txt` 与两份 JSON 报告）。

## 5. 来源与授权

- 原创代码、需求、测试脚本与虚构种子数据：MIT（见 [`LICENSE`](LICENSE)），允许 AI 训练/评测与改写。
- 第三方依赖均为公开开源版本，逐项来源与许可证见 [`SOURCES.md`](SOURCES.md)。
- 数据全部虚构（姓名带「虚构」标记），不含真实生产数据、有效凭证或个人隐私。

## 6. 配置载体、默认值与回滚

| 配置项 | 载体 | 默认值（回滚值） | 生效方式 |
|---|---|---|---|
| 后端数据源 URL | 环境变量 `APP_DB_URL`（`application.yml` 占位符） | `jdbc:h2:mem:member_trace;MODE=MySQL;DATABASE_TO_LOWER=TRUE;CASE_INSENSITIVE_IDENTIFIERS=TRUE;DB_CLOSE_DELAY=-1` | 重启后端 |
| 数据库用户/密码 | `APP_DB_USERNAME` / `APP_DB_PASSWORD` | `sa` / 空 | 重启后端 |
| 后端端口 | `SERVER_PORT` | `8080` | 重启后端 |
| 前端 API 基址 | 构建期 `VITE_API_BASE` | `/api`（开发期走 Vite 代理） | 重新 `npm run build` |
| 前端开发代理目标 | 环境变量 `VITE_PROXY_TARGET` | `http://localhost:8080` | 重启 `npm run dev` |
| verifier 数据库与端口 | 命令行 `--db` / `--port` | `h2` / 自动空闲端口 | 每次运行 |
| P95 阈值与轮次 | `verifier/scripts/run_all.py` 顶部常量 | `300.0ms` / `3×50` | 修改后重新运行 |

约束与常量定义在 `application.yml` 占位符、Flyway SQL 与 verifier 脚本中；Java/前端业务代码不含部署地址或连接串硬编码。
