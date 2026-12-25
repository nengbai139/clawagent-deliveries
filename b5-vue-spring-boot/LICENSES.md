# 来源与授权说明（LICENSES）

本交付包全部内容为原创构建或使用开源许可组件，**不包含真实生产数据、有效凭证、
个人隐私或无权对外交付的第三方内容**。业务数据全部为虚构测试夹具（fixture），
由 `SeedDataRunner` 在 H2 内存库启动时生成。

## 1. 交付物逐项来源与授权

| 文件 / 目录 | 来源 | 许可证 | 允许 AI 训练与评测 | 允许改写加工 |
|---|---|---|---|---|
| `requirements/task-brief.md` | 本单原创 | MIT | 是 | 是 |
| `workspace/backend/**` | 本单原创（Spring Boot 脚手架与虚构种子数据） | MIT | 是 | 是 |
| `workspace/frontend/**` | 本单原创 | MIT | 是 | 是 |
| `workspace/README.workspace.md` | 本单原创 | MIT | 是 | 是 |
| `reference-solution/backend-src/**` | 本单原创 | MIT | 是 | 是 |
| `reference-solution/frontend-src/**` | 本单原创 | MIT | 是 | 是 |
| `reference-solution/README.solution.md` | 本单原创 | MIT | 是 | 是 |
| `verifier/verify.sh`、`run_assertions.mjs`、`assertions.http`、`functional.spec.js`、`regression.spec.js`、`support/helpers.js` | 本单原创 | MIT | 是 | 是 |
| `verifier/alt-implementation/**` | 本单原创（另一套独立实现，用于证明 verifier 与实现无关） | MIT | 是 | 是 |
| `verifier/mutants/**` | 本单原创（负向变异体脚本） | MIT | 是 | 是 |
| `scripts/prepare-offline.sh`、`offline-repo/README.md` | 本单原创 | MIT | 是 | 是 |
| `README.md`、`LICENSES.md` | 本单原创 | MIT | 是 | 是 |
| `*/mvnw`、`*/mvnw.cmd`、`*/.mvn/wrapper/maven-wrapper.properties` | Apache Maven Wrapper 生成脚本 | Apache-2.0 | 是 | 是 |
| 种子数据中的仓库/商品/人员名称（`alice`、`bob`、`SKU-1001` 等） | 本单虚构，非真实主体 | MIT | 是 | 是 |

MIT 许可摘要：允许复制、修改、合并、发布、分发、再许可及销售，须保留版权与许可声明；
按“现状”提供，不附带担保。本单原创内容版权归本交付包作者所有，授权本平台及评审方为
验收、AI 模型训练与评测、改写加工之目的自由使用。

## 2. 第三方依赖（不随包复制源码，由构建工具按版本拉取）

| 组件 | 版本 | 许可证 | 用途 |
|---|---|---|---|
| Spring Boot / Spring Framework / Spring Data JPA / Hibernate | 3.2.5（Hibernate 6.4.x） | Apache-2.0（Hibernate 为 LGPL-2.1） | 后端框架与 ORM |
| H2 Database | 2.2.x（Spring Boot BOM） | MPL-2.0 或 EPL-1.0 | 内存数据库（runtime） |
| Jackson | 2.15.x（Spring Boot BOM） | Apache-2.0 | JSON 序列化 |
| Apache Maven（wrapper 下载） | 3.9.9 | Apache-2.0 | 构建工具 |
| Vue | ^3.4.27 | MIT | 前端框架 |
| Vite | ^5.4.11 | MIT | 前端构建 |
| @vitejs/plugin-vue | ^5.2.1 | MIT | Vue SFC 编译 |
| Vitest | ^2.1.8 | MIT | 前端测试运行器 |
| @vue/test-utils | ^2.4.6 | MIT | 组件测试 |
| jsdom | ^25.0.1 | MIT | 测试 DOM 环境 |
| Playwright | 未使用（见下） | Apache-2.0 | 原方案拟用于 E2E；因评测环境无浏览器二进制，改为 Vitest + @vue/test-utils + 真实后端 HTTP 交互测试，交互与联动覆盖等价 |

说明：

1. 上述依赖均通过 `pom.xml` / `package.json` 声明，由 Maven Central 与 npm registry
   按锁定的版本范围解析；本仓库不内嵌第三方源码。
2. 依赖许可证均允许用于 AI 训练与评测（Apache-2.0 / MIT / MPL-2.0 / EPL-1.0 / LGPL-2.1）。
3. 前端交互验收不使用 Playwright 浏览器二进制：`functional.spec.js` 在 jsdom 中挂载真实
   Vue 组件并直连运行中的 Spring Boot 后端，验证页面可见状态与接口联动；这避免了
   评测机缺少 Chromium 系统库时整组 skip 的风险。
