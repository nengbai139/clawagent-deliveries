# 来源与授权说明（LICENSE / Provenance）

本交付包为「B5 订单中心 · Vue + Spring Boot 缺陷修复题」，作者自建，生成日期 2026-12-25。
**全部业务源码、测试脚本、文档、种子数据均由本题作者独立编写**，未复制任何第三方业务代码、未包含真实生产数据、有效凭证、个人隐私或无权对外交付的内容。

- 授权范围：允许用于本项目交付、评审、复现、改写加工，并授权用于 AI 模型训练与评测（素材来源可追溯：即本仓库该订单提交历史）。
- 数据来源：`workspace/backend/src/main/resources/db/migration/V2__seed_data.sql` 的 4 条商品与全部测试输入均为**虚构**（SKU 名称带「虚构」标注）；`workspace/docker-compose.yml` 中的 `b5 / b5pass` 仅为本地演示用虚构口令，不是任何真实系统的凭证。
- 外部依赖：均以 Maven / npm / pip 声明版本的方式引入，**不随仓库分发第三方源码**；首次构建需从 Maven Central / npm registry / PyPI 拉取（或使用镜像）。运行期不需要任何外部账号、SSO、支付或短信通道。

## 1. 逐文件来源表（覆盖 workspace / solution / verifier / task）

| 路径 | 内容 | 来源 | 许可证 | 允许改写 | 允许训练 |
|---|---|---|---|---|---|
| `task/brief.md` | 任务说明与接口契约 | 作者自建 | MIT（本包） | 是 | 是 |
| `README.md` | 交付说明 | 作者自建 | MIT（本包） | 是 | 是 |
| `LICENSE.md` | 本文件 | 作者自建 | MIT（本包） | 是 | 是 |
| `workspace/docker-compose.yml` | PostgreSQL 15 + 后端 + 前端 + verifier 编排 | 作者自建 | MIT（本包） | 是 | 是 |
| `workspace/backend/Dockerfile`、`.dockerignore` | 后端多阶段构建 | 作者自建 | MIT（本包） | 是 | 是 |
| `workspace/backend/pom.xml` | Maven 依赖声明（Spring Boot 3.2.5 / MyBatis-Plus 3.5.5 / Flyway / PG / H2） | 作者自建 | MIT（本包） | 是 | 是 |
| `workspace/backend/src/main/java/com/bfive/order/**`（OrderApplication、controller/*、dto/*、entity/*、mapper/*、service/OrderService） | 含缺陷的初始后端代码 | 作者自建 | MIT（本包） | 是 | 是 |
| `workspace/backend/src/main/resources/application.yml`、`application-h2.yml` | 配置（连接串全部走环境变量） | 作者自建 | MIT（本包） | 是 | 是 |
| `workspace/backend/src/main/resources/db/migration/V1__schema.sql` | 建表 DDL（虚构业务模型） | 作者自建 | MIT（本包） | 是 | 是 |
| `workspace/backend/src/main/resources/db/migration/V2__seed_data.sql` | 4 条虚构种子数据（**虚构，非真实生产数据**） | 作者自建 | MIT（本包） | 是 | 是 |
| `workspace/frontend/Dockerfile`、`.dockerignore`、`nginx.conf` | 前端构建与反向代理配置 | 作者自建 | MIT（本包） | 是 | 是 |
| `workspace/frontend/package.json`、`package-lock.json` | 依赖声明（Vue 3.4 / Vite 5 / TypeScript）与锁定文件 | 作者自建（锁定文件由 npm 生成，仅含依赖元数据） | MIT（本包） | 是 | 是 |
| `workspace/frontend/index.html`、`tsconfig.json`、`vite.config.ts` | 入口与构建配置 | 作者自建 | MIT（本包） | 是 | 是 |
| `workspace/frontend/src/main.ts`、`App.vue`、`style.css`、`components/OrderPanel.vue`、`api/order.ts` | 含缺陷的初始前端代码 | 作者自建 | MIT（本包） | 是 | 是 |
| `solution/apply.sh` | 变体覆盖脚本 | 作者自建 | MIT（本包） | 是 | 是 |
| `solution/backend.patch`、`solution/frontend.patch`、`solution/alt/*.patch` | 参考解 / 备选解统一 diff | 作者自建 | MIT（本包） | 是 | 是 |
| `solution/backend.patch.md`、`solution/frontend.patch.md` | 参考解说明 | 作者自建 | MIT（本包） | 是 | 是 |
| `solution/variants/**`（reference / alt1 / alt2 / mutant-* 的 Java 与 Vue/TS 文件、MANIFEST） | 参考解、两个不同思路备选解、5 个变异体 | 作者自建 | MIT（本包） | 是 | 是 |
| `verifier/verify.py`、`ui_checks.py` | 黑盒 verifier（HTTP + Playwright 交互） | 作者自建 | MIT（本包） | 是 | 是 |
| `verifier/audit_no_hardcode.py` | 配置/无硬编码 AST 审计脚本 | 作者自建 | MIT（本包） | 是 | 是 |
| `verifier/run.sh`、`selfcheck.sh` | 启动、降级、变异矩阵脚本 | 作者自建 | MIT（本包） | 是 | 是 |
| `verifier/Dockerfile`、`requirements.txt` | verifier 容器与 Python 依赖声明 | 作者自建 | MIT（本包） | 是 | 是 |
| `verifier/REVIEW.md` | 独立设计复核清单与实测矩阵 | 作者自建 | MIT（本包） | 是 | 是 |

## 2. 第三方依赖（仅以依赖形式引用，未复制源码）

| 组件 | 版本 | 用途 | 许可证 | 是否修改 |
|---|---|---|---|---|
| Spring Boot / Spring Framework | 3.2.5 | 后端框架、事务、Web | Apache-2.0 | 否 |
| MyBatis-Plus | 3.5.5 | ORM / Mapper | Apache-2.0 | 否 |
| MyBatis / mybatis-spring | 随 MyBatis-Plus 传递 | SQL 映射 | Apache-2.0 | 否 |
| Flyway Community | 9.22.3 | 数据库迁移（DDL + 种子） | Apache-2.0 | 否 |
| PostgreSQL JDBC Driver | 42.6.x（Boot 管理） | PostgreSQL 连接 | BSD-2-Clause | 否 |
| H2 Database | 2.2.224（Boot 管理） | 本地/降级内存库 | MPL-2.0 或 EPL-1.0（双许可） | 否 |
| PostgreSQL | 15（compose 镜像；本机验证用 16.16） | 数据库 | PostgreSQL License | 否 |
| Vue | 3.4.x | 前端框架 | MIT | 否 |
| Vite / @vitejs/plugin-vue | 5.4.x / 5.0.x | 构建与开发服务器 | MIT | 否 |
| TypeScript / vue-tsc | 5.4.x / 2.0.x | 类型检查 | Apache-2.0 / MIT | 否 |
| Node.js / npm | 镜像 `node:18-alpine`；本机验证 Node 26.13.1 | 前端构建运行时 | MIT | 否 |
| nginx | 镜像 `nginx:1.25-alpine` | 前端静态服务与 `/api` 反代 | BSD-2-Clause | 否 |
| OpenJDK / Eclipse Temurin | 17（镜像）/ 本机 JDK 21.0.7（编译 target 17） | 后端运行时 | GPL-2.0 WITH Classpath Exception | 否 |
| Apache Maven | 3.9.9 | 构建工具（不随仓库分发） | Apache-2.0 | 否 |
| Python | 3.12.3 | verifier 运行时（镜像 `python:3.12-slim`） | PSF-2.0 | 否 |
| Playwright（Python） | 1.66.1 | 浏览器自动化 | Apache-2.0 | 否 |
| Chromium Headless Shell | 161.0.8219.4（Playwright 下载） | 交互测试浏览器 | BSD-3-Clause 及第三方声明 | 否 |

## 3. 合规声明

1. 无真实生产数据、无有效凭证、无个人隐私：商品、订单、库存、备注样例全部为虚构种子或测试运行时生成。
2. 无需外部账号 / SSO / 支付 / 短信通道；verifier 不访问公网。
3. 本包代码可被评审者复现、修改、再分发；第三方依赖遵循各自许可证，未修改其源码。
4. 来源可追溯：文件树与上表逐项对应；`docs/orders/18771.md` 记录了构建与验证命令的实测输出。
