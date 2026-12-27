# 来源与授权说明（LICENSE.sources.md）

本交付包用于「用户轨迹采集与查询 · React + Node 接口联调」训练/评测题。
以下逐项列出包内素材与代码来源、许可证及是否允许改写与用于 AI 模型训练/评测。

## 1. 包内自建内容

| 内容 | 路径 | 来源 | 许可证 | 可改写 | 可用于 AI 模型训练/评测 |
|---|---|---|---|---|---|
| 任务说明、需求条目 | `README.md`、`requirements/brief.md` | 本单作者原创编写 | 随本交付包提供，可自由使用 | 是 | 是 |
| 初始 workspace（服务端/前端骨架） | `workspace/` | 本单作者原创编写 | 随本交付包提供，可自由使用 | 是 | 是 |
| 参考解 | `solution/` | 本单作者原创编写 | 随本交付包提供，可自由使用 | 是 | 是 |
| verifier 与用例 | `verifier/verify.sh`、`verifier/run_cases.mjs`、`verifier/frontend_check.mjs`、`verifier/cases.json`、`verifier/selfcheck.sh` | 本单作者原创编写 | 随本交付包提供，可自由使用 | 是 | 是 |
| 另一份独立正确实现（用于验收标准 4） | `verifier/fixtures/alternate/` | 本单作者原创编写，与参考解无共用实现代码 | 随本交付包提供，可自由使用 | 是 | 是 |
| 种子/测试数据 | `workspace/server/seed.js`、`solution/server/seed.js`、`verifier/cases.json` | 全部为虚构数据（`seed-user-*`、`{{runId}}-*` 等合成标识），无真实生产数据、无有效凭证、无个人隐私 | 随本交付包提供，可自由使用 | 是 | 是 |
| 文档与验收报告模板/结果 | `docs/orders/19069.md`、`verifier/report.md` | 本单作者原创 / 本地实际运行生成 | 随本交付包提供，可自由使用 | 是 | 是 |

## 2. 第三方开源依赖

依赖通过 npm 安装，未在包内再分发源码；各自保留上游许可证。
以下许可证均允许商用、修改与再分发，可用于 AI 模型训练/评测（经公开 npm 源获取原包及其 LICENSE 文件）。

| 依赖 | 版本范围 | 用途 | 许可证 | 可商用 | 可改写 | 可用于训练/评测 |
|---|---|---|---|---|---|---|
| `express` | `^4.22.3` | Node HTTP 服务框架 | MIT | 是 | 是 | 是 |
| `sql.js` | `^1.17.0` | 纯 WASM 的 SQLite（本地 SQLite 文件存储） | MIT | 是 | 是 | 是 |
| `react` | `^18.3.1` | 前端 UI 框架 | MIT | 是 | 是 | 是 |
| `react-dom` | `^18.3.1` | React DOM 渲染 | MIT | 是 | 是 | 是 |
| `vite` | `^5.4.21` | 前端构建/开发服务器 | MIT | 是 | 是 | 是 |
| `@vitejs/plugin-react` | `^4.7.0` | Vite React 插件 | MIT | 是 | 是 | 是 |
| `esbuild` | `^0.21.5` | verifier 中打包前端以做交互断言（JSX 转译） | MIT | 是 | 是 | 是 |
| `jsdom` | `^25.0.1` | verifier 中挂载 React 页面做 DOM 交互断言 | MIT | 是 | 是 | 是 |

> 第三方依赖的间接依赖（transitive dependencies）按其各自 `node_modules/*/LICENSE` 中的许可证执行；
> 实际安装版本见 `workspace/server/package-lock.json` 与 `workspace/client/package-lock.json`。

## 3. 合规声明

- 无真实生产数据、无有效凭证（示例令牌 `dev-token` 仅为本地开发默认值）、无个人隐私信息。
- 所有代码、测试数据与文档均为本单作者自建或由虚构 fixture/seed 生成，来源可追溯。
- 第三方依赖均为 MIT 许可证，允许用于 AI 模型训练与评测；未引入任何许可证不明或禁止训练/改写的素材。