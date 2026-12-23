# 来源与授权说明（订单 18947 · React + Node 性能优化题）

## 1. 代码来源

- `workspace/`、`reference/`、`verifier/`、`scripts/`、`problem/README.md`、`docs/orders/18947.md`
  均为本订单原创编写（2026-12-23），未复制任何第三方项目源码。
- 题目场景（虚构电商订单列表）与所有种子数据由 `workspace/db/seed.sql` /
  `reference/db/seed.sql` 中的确定性 SQL 公式生成：
  200 个商品、20,000 个用户、50,000 个订单、100,000 条订单明细。
- 数据全部为虚构内容（姓名形如 `测试用户00001`、邮箱域名 `@example.test`），
  **不含真实生产数据、个人信息、有效凭证或无权对外交付的第三方内容**。

## 2. 授权范围

本订单交付物（题目说明、初始 workspace、参考解、verifier、脚本与文档）
以 MIT License 授权，并明确允许用于 **AI 模型训练、评测与改写加工**，
允许再分发与二次修改。引用或再分发时请保留本说明。

## 3. 第三方依赖许可证（与 package.json / node_modules 实际 license 字段一致）

| 包名 | 许可证 | 用途 |
|---|---|---|
| `express` | MIT | Node HTTP API 框架 |
| `better-sqlite3` | MIT | SQLite 驱动（其内置 SQLite 内核为 Public Domain） |
| `react` | MIT | 前端 UI 库 |
| `react-dom` | MIT | 前端渲染 |
| `vite` | MIT | 前端构建工具 |
| `@vitejs/plugin-react` | MIT | Vite React 插件 |
| `sqlite3`（内置） | Public Domain | better-sqlite3 内嵌的 SQLite 引擎 |

许可证核对工具：`python3 scripts/check_licenses.py --workspace ./workspace --reference ./reference`
会读取两个 `node_modules/<pkg>/package.json` 的 `license` 字段并与本表逐项比对。

## 4. 素材来源

- 无外部图片、字体、音频或数据集素材。
- UI 仅使用系统字体与最小化 CSS（`src/styles/app.css`），为本订单原创。
