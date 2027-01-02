# 来源与授权说明（订单 20328）

本交付物为「SvelteKit 全栈 · 性能优化」完整题目包，四类工件（任务说明、初始
workspace、参考解、verifier）全部为本单新写的原创代码，不包含任何真实生产数据、
有效凭证、个人隐私或无权对外交付的第三方内容。

## 1. 逐文件来源（自写代码，MIT，见 `LICENSE.md`）

以下文件均为本单从零编写/由本单脚本生成，授权覆盖 AI 模型训练、评测与改写加工：

| 路径 | 性质 | 来源与授权 |
| --- | --- | --- |
| `reference/.gitignore` | 工程配置 | 自写（MIT，见 `LICENSE.md`） |
| `reference/migrations/001_initial.down.sql` | SQL 迁移 | 自写（MIT，见 `LICENSE.md`） |
| `reference/migrations/001_initial.up.sql` | SQL 迁移 | 自写（MIT，见 `LICENSE.md`） |
| `reference/package.json` | 工程配置 | 自写（MIT，见 `LICENSE.md`） |
| `reference/package-lock.json` | npm 公共依赖 lockfile（由 `npm install` 生成，不入库 node_modules） | 自写（MIT，见 `LICENSE.md`） |
| `reference/README.md` | 文档/任务说明 | 自写（MIT，见 `LICENSE.md`） |
| `reference/scripts/migrate.mjs` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `reference/scripts/seed.mjs` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `reference/src/app.html` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `reference/src/lib/db/adapter.d.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `reference/src/lib/db/adapter.mjs` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `reference/src/lib/db/config.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `reference/src/lib/db/params.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `reference/src/lib/db/queries.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `reference/src/lib/types.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `reference/src/routes/api/health/+server.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `reference/src/routes/api/v1/products/[id]/+server.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `reference/src/routes/api/v1/products/+server.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `reference/src/routes/+layout.svelte` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `reference/src/routes/+page.server.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `reference/src/routes/+page.svelte` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `reference/src/routes/products/[id]/+page.server.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `reference/src/routes/products/[id]/+page.svelte` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `reference/svelte.config.js` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `reference/tsconfig.json` | 工程配置 | 自写（MIT，见 `LICENSE.md`） |
| `reference/vite.config.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `tests/order20328/acceptance.test.mjs` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `tests/order20328/config_audit.mjs` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `tests/order20328/fixtures/alternative_queries.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `tests/order20328/fixtures/gaming_queries.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `verifier/lib/http_checks.mjs` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `verifier/lib/mig_probe.mjs` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `verifier/verify.sh` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/.gitignore` | 工程配置 | 自写（MIT，见 `LICENSE.md`） |
| `workspace/migrations/001_initial.down.sql` | SQL 迁移 | 自写（MIT，见 `LICENSE.md`） |
| `workspace/migrations/001_initial.up.sql` | SQL 迁移 | 自写（MIT，见 `LICENSE.md`） |
| `workspace/package.json` | 工程配置 | 自写（MIT，见 `LICENSE.md`） |
| `workspace/package-lock.json` | npm 公共依赖 lockfile（由 `npm install` 生成，不入库 node_modules） | 自写（MIT，见 `LICENSE.md`） |
| `workspace/README.md` | 文档/任务说明 | 自写（MIT，见 `LICENSE.md`） |
| `workspace/scripts/migrate.mjs` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/scripts/seed.mjs` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/src/app.html` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/src/lib/db/adapter.d.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/src/lib/db/adapter.mjs` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/src/lib/db/config.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/src/lib/db/params.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/src/lib/db/queries.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/src/lib/types.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/src/routes/api/health/+server.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/src/routes/api/v1/products/[id]/+server.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/src/routes/api/v1/products/+server.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/src/routes/+layout.svelte` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/src/routes/+page.server.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/src/routes/+page.svelte` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/src/routes/products/[id]/+page.server.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/src/routes/products/[id]/+page.svelte` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/svelte.config.js` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |
| `workspace/tsconfig.json` | 工程配置 | 自写（MIT，见 `LICENSE.md`） |
| `workspace/vite.config.ts` | 自写源码/脚本/verifier | 自写（MIT，见 `LICENSE.md`） |

另含交付说明 `docs/orders/20328.md`、`SOURCES.md`、`LICENSE.md`，均为自写（MIT）。
`package-lock.json` 由 npm 依据下列公共依赖生成；`node_modules/` 与构建产物
（`build/`、`.svelte-kit/`、`data/`）不入库。

## 2. 第三方公共依赖（npm registry，仅作为运行/测试依赖，不修改其源码）

| 包 | 版本 | 许可证 | 用途 |
| --- | --- | --- | --- |
| `@sveltejs/kit` | 2.70.4 | MIT | SvelteKit 全栈框架 |
| `svelte` | 5.64.0 | MIT | 前端组件运行时/编译器 |
| `vite` | 7.3.8 | MIT | 构建工具 |
| `@sveltejs/vite-plugin-svelte` | 6.2.4 | MIT | Svelte 的 Vite 插件 |
| `@sveltejs/adapter-node` | 5.5.8 | MIT | Node 生产构建适配器 |
| `sql.js` | 1.17.0 | MIT | 纯 JS/WASM SQLite 兜底驱动 |
| `better-sqlite3` | 12.6.0 (`optionalDependencies`) | MIT | 原生 SQLite 主驱动（不可用时自动回退 `sql.js`） |
| `typescript` | 5.9.3 | Apache-2.0 | 类型检查/配置 AST 审计工具 |

以上依赖均为公开 npm 包，许可证允许再分发与修改；本交付物未复制其源码进仓库
（`node_modules/` 不入库，由 `npm install` 按 `package-lock.json` 还原）。

## 3. 数据来源

- `scripts/seed.mjs` 生成的 200 条产品、500 条订单、50 条订单行/单（共 25,000 条
  `order_items`）全部由确定性伪随机数（`mulberry32`）合成：产品名 `Product 0001`
  等、客户名 `Customer 001` 等、订单号 `ORD-000001` 等均为虚构。
- verifier 使用独立种子 `--seed 90210` 重新建库，避免任何针对默认种子的硬编码。
- 不含真实生产数据、有效凭证、个人隐私或需要外部账号的服务。

## 4. 合规

- 无真实生产数据、无有效凭证、无个人隐私。
- 无无权对外交付的第三方内容；所有第三方依赖均为开源许可证（MIT / Apache-2.0）。
- 授权覆盖 AI 模型训练、评测与改写加工，详见 `LICENSE.md`。