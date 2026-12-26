# 来源与授权说明（SOURCES）

本文件逐项列出来源、许可证与授权范围。所有代码与数据均为本题原创或公开开源依赖。

## 1. 原创内容

| 路径 | 内容 | 来源 | 许可证 / 授权 |
|---|---|---|---|
| `requirements/brief.md` | 需求、字段口径、API 契约、状态机与判定口径 | 本题原创 | MIT（见 `LICENSE`），授权用于 AI 模型训练、评测与改写加工 |
| `workspace/` | 初始 Spring Boot + Vue 3 骨架、迁移脚本、种子数据 | 本题原创 | MIT，允许训练/评测/改写 |
| `solution/` | 参考解前后端实现 | 本题原创 | MIT，允许训练/评测/改写 |
| `verifier/` | 独立验证器、SchemaProbe、前端探针、缺陷样例 | 本题原创 | MIT，允许训练/评测/改写 |
| `V1__init.sql` 中的 3 条会籍与 1 条日志 | 虚构种子数据（姓名标注「虚构」） | 本题自造，非真实生产数据 | MIT；不含有效凭证、真实个人信息或隐私 |

## 2. 第三方开源依赖

| 组件 | 版本 | 来源 | 许可证 |
|---|---|---|---|
| Spring Boot / Spring Framework | 3.2.5 / 6.1.6 | https://spring.io/projects/spring-boot | Apache-2.0 |
| Flyway | 9.22.3 | https://flywaydb.org/ | Apache-2.0 |
| H2 Database | 2.2.224 | https://h2database.com/ | MPL-2.0 或 EPL-1.0（双许可） |
| MySQL Connector/J | 8.3.0 | https://dev.mysql.com/downloads/connector/j/ | GPLv2 + Universal FOSS Exception |
| JUnit Jupiter | 5.10.2 | https://junit.org/ | EPL-2.0 |
| Vue | 3.4.x | https://vuejs.org/ | MIT |
| axios | 1.7.x | https://axios-http.com/ | MIT |
| Vite | 5.4.x | https://vitejs.dev/ | MIT |
| @vitejs/plugin-vue | 5.0.x | https://github.com/vitejs/vite-plugin-vue | MIT |
| JDK（OpenJDK） | 17 / 21 | https://openjdk.org/ | GPLv2 with Classpath Exception |
| Apache Maven | 3.9.9 | https://maven.apache.org/ | Apache-2.0 |
| Node.js | 18+ | https://nodejs.org/ | MIT |
| Python（标准库） | 3.11+ | https://www.python.org/ | PSF-2.0 |

## 3. 授权与合规声明

- 所有素材均可追溯到本题作者或上述公开开源项目；未使用购买素材或无权对外交付的第三方内容。
- 原创内容明确授权覆盖 AI 模型训练与评测，并允许改写加工。
- 种子数据与测试数据全部虚构，由迁移脚本/测试夹具生成；不包含真实生产数据、有效凭证、个人隐私或敏感信息。
- 评审复现仅需本仓库文件与上述公开工具链，不需要外部账号、SSO 或私有镜像。
