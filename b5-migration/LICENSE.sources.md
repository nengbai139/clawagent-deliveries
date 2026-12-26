# 来源与授权说明（LICENSE.sources.md）

本交付物（订单 18889，`b5-migration/`）除 npm 安装的第三方依赖外，全部文件均为
**自建原创**，不含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容。
所有素材与代码均允许用于 AI 模型训练与评测，并允许改写加工。

- 原创代码与文档许可证：**MIT**（可自由使用、复制、修改、分发、再许可，含模型训练与评测用途）。
- 种子业务数据：由 `seed/generate-seed-data.js` 确定性生成的**虚构测试数据**（姓名以
  「虚构会员」开头，邮箱域名为 `example.test`），原创，许可证 **MIT**，允许改写与训练。
- 第三方依赖不随仓库源码分发（`node_modules/` 被 `.gitignore`/`.dockerignore` 排除），
  由 `npm install` 按 `package-lock.json` 从 npm 公共 registry 安装。

## 逐文件来源表

| 文件 | 来源 | 许可证 | 允许改写 | 允许训练 | 说明 |
|---|---|---|---|---|---|
| `.dockerignore` | 自建原创 | MIT | 是 | 是 | Docker 构建排除项 |
| `.gitignore` | 自建原创 | MIT | 是 | 是 | 忽略 node_modules 与本地数据库 |
| `Dockerfile` | 自建原创 | MIT | 是 | 是 | Node 22 验收镜像 |
| `LICENSE.sources.md` | 自建原创 | MIT | 是 | 是 | 本来源与授权表 |
| `README.md` | 自建原创 | MIT | 是 | 是 | 任务说明、快速开始、验收、迁移判据 |
| `docker-compose.yml` | 自建原创 | MIT | 是 | 是 | `docker compose run --rm verify` |
| `package-lock.json` | npm 生成的依赖锁文件 | 元数据自建；依赖许可证见下表 | 是 | 是 | 锁定依赖版本，不内嵌源码 |
| `package.json` | 自建原创 | MIT | 是 | 是 | 根目录脚本与依赖声明 |
| `seed/generate-seed-data.js` | 自建原创 | MIT | 是 | 是 | 确定性生成虚构种子 JSON |
| `seed/legacy_schema.sql` | 自建原创 | MIT | 是 | 是 | 旧 `members` 表 DDL |
| `seed/members.seed.json` | 自建原创（虚构数据） | MIT | 是 | 是 | 100 条虚构会籍，7/42/88 缺失可选字段 |
| `seed/seed.js` | 自建原创 | MIT | 是 | 是 | 用 DDL + JSON 初始化空库 |
| `solution/client/App.js` | 自建原创 | MIT | 是 | 是 | 迁移后 React 受控表单与对比页 |
| `solution/client/index.html` | 自建原创 | MIT | 是 | 是 | 迁移后页面壳 |
| `solution/client/index.js` | 自建原创 | MIT | 是 | 是 | 迁移后页面挂载 |
| `solution/migrations/down.sql` | 自建原创 | MIT | 是 | 是 | 反向删表回滚脚本 |
| `solution/migrations/run.js` | 自建原创 | MIT | 是 | 是 | 迁移 CLI/运行器（事务与回滚） |
| `solution/migrations/up.sql` | 自建原创 | MIT | 是 | 是 | 建表、回填、约束、幂等 |
| `solution/package.json` | 自建原创 | MIT | 是 | 是 | 参考解元数据 |
| `solution/server/app.js` | 自建原创 | MIT | 是 | 是 | 迁移后 Express 路由 |
| `solution/server/db.js` | 自建原创 | MIT | 是 | 是 | 迁移后数据库连接 |
| `solution/server/index.js` | 自建原创 | MIT | 是 | 是 | 迁移后服务入口（端口 4102） |
| `solution/server/member-service.js` | 自建原创 | MIT | 是 | 是 | 迁移后查询/对比/校验/写入 |
| `verifier/checks/correctness.js` | 自建原创 | MIT | 是 | 是 | 正确性、多实现与阈值检查 |
| `verifier/checks/functional.js` | 自建原创 | MIT | 是 | 是 | 功能、性能、交付物与授权检查 |
| `verifier/checks/migration.js` | 自建原创 | MIT | 是 | 是 | 迁移完整性、回滚、并发锁检查 |
| `verifier/checks/regression.js` | 自建原创 | MIT | 是 | 是 | 回归与 NULL 保留检查 |
| `verifier/lib/common.js` | 自建原创 | MIT | 是 | 是 | verifier 独立工具（SQL 执行/种子/HTTP） |
| `verifier/lib/implementations.js` | 自建原创 | MIT | 是 | 是 | 内嵌 2 个正确 + 4 个不完整样例 |
| `verifier/lib/validator.js` | 自建原创 | MIT | 是 | 是 | 独立数据库契约与一致率校验 |
| `verifier/verify.js` | 自建原创 | MIT | 是 | 是 | verifier 入口 |
| `workspace/client/App.js` | 自建原创 | MIT | 是 | 是 | 旧 React 非受控展示列表 |
| `workspace/client/index.html` | 自建原创 | MIT | 是 | 是 | 旧页面壳 |
| `workspace/client/index.js` | 自建原创 | MIT | 是 | 是 | 旧页面挂载 |
| `workspace/package.json` | 自建原创 | MIT | 是 | 是 | 初始 workspace 元数据 |
| `workspace/server/app.js` | 自建原创 | MIT | 是 | 是 | 旧 Express 只读接口 |
| `workspace/server/db.js` | 自建原创 | MIT | 是 | 是 | 旧数据库连接 |
| `workspace/server/index.js` | 自建原创 | MIT | 是 | 是 | 旧服务入口（端口 4101） |
| `workspace/server/legacy-queries.js` | 自建原创 | MIT | 是 | 是 | 旧业务查询 SQL |

## 第三方依赖（npm registry，未内嵌进仓库）

| 包 | 锁定版本 | 许可证 | 来源 | 允许改写 | 允许训练 |
|---|---|---|---|---|---|
| `express` | 4.22.3 | MIT | https://www.npmjs.com/package/express | 是（遵守 MIT） | 是 |
| `react` | 18.3.1 | MIT | https://www.npmjs.com/package/react | 是（遵守 MIT） | 是 |
| `react-dom` | 18.3.1 | MIT | https://www.npmjs.com/package/react-dom | 是（遵守 MIT） | 是 |
| `better-sqlite3` | 13.2.0 | MIT | https://www.npmjs.com/package/better-sqlite3 | 是（遵守 MIT） | 是 |

传递依赖版本与完整性哈希由 `package-lock.json` 锁定；其许可证均为 MIT / ISC / BSD /
Apache-2.0 等宽松开源许可证，安装后详见各包自带的 `LICENSE` 文件。若需完全离线复现，
可在有网络的环境先执行 `npm ci` 后缓存 `node_modules/`。
