# 来源与授权说明（SOURCES）

## 1. 总体声明

- 本题（跨端学习轨迹看板）全部代码、任务说明、种子数据与测试数据均由本交付方工程师原创编写，除下述开源依赖外不含任何第三方素材。
- 数据全部为**虚构 fixture**：会话/轨迹标题、负责人代号（`lin`、`zhou`、`chen`、`wu`、`verify-bot`）均为占位示例，**不含真实生产数据、个人信息、有效凭证或无权对外交付的第三方内容**。种子数据可由 `seed/*.json` 静态重新生成，不访问网络与数据库。
- 授权：本题交付物整体按 **MIT License** 授权，允许用于 AI 模型**训练**、评测、复制与**改写**加工。
- 校验方式：`verifier/assertions.js` 的 P03 检查核验本文件对全部运行素材的逐项覆盖。

## 2. 逐文件来源清单

| 文件 | 作者 / 来源 | 许可证 | 可训练 | 可改写 | 说明 |
|---|---|---|---|---|---|
| `TASK.md` | 本交付方原创 | MIT | 是 | 是 | 题目说明、接口契约、跨端断点与验收口径 |
| `workspace/server.js` | 本交付方原创 | MIT | 是 | 是 | Express 初始骨架（含 TODO，未含参考解） |
| `workspace/src/App.jsx` | 本交付方原创 | MIT | 是 | 是 | React 初始骨架（桌面最小布局） |
| `workspace/src/main.jsx` | 本交付方原创 | MIT | 是 | 是 | React 挂载入口 |
| `workspace/src/styles.css` | 本交付方原创 | MIT | 是 | 是 | 初始样式（仅桌面态） |
| `workspace/index.html` | 本交付方原创 | MIT | 是 | 是 | Vite HTML 入口 |
| `workspace/vite.config.js` | 本交付方原创 | MIT | 是 | 是 | Vite 配置与 `/api` 代理 |
| `workspace/scripts/dev.js` | 本交付方原创 | MIT | 是 | 是 | 同时拉起 API 与 Vite dev server |
| `workspace/.env.example` | 本交付方原创 | MIT | 是 | 是 | 环境变量样例（端口/种子目录/阈值） |
| `workspace/README.md` | 本交付方原创 | MIT | 是 | 是 | 起点说明 |
| `workspace/seed/sessions.json` | 本交付方原创（虚构数据） | MIT | 是 | 是 | 4 条虚构会话，含内部字段用于泄露检查 |
| `workspace/seed/tracks.json` | 本交付方原创（虚构数据） | MIT | 是 | 是 | 6 条虚构轨迹，`track_id` 101–106 |
| `reference/server.js` | 本交付方原创 | MIT | 是 | 是 | 完整参考实现（Express 4，内存存储，字段白名单） |
| `reference/src/App.jsx` | 本交付方原创 | MIT | 是 | 是 | 完整参考实现（`matchMedia` 断点 + 移动抽屉） |
| `reference/src/main.jsx` | 本交付方原创 | MIT | 是 | 是 | React 挂载入口 |
| `reference/src/styles.css` | 本交付方原创 | MIT | 是 | 是 | 桌面/移动双态样式（`<=767px` 单栏） |
| `reference/index.html` | 本交付方原创 | MIT | 是 | 是 | Vite HTML 入口 |
| `reference/vite.config.js` | 本交付方原创 | MIT | 是 | 是 | Vite 配置与 `/api` 代理 |
| `reference/scripts/dev.js` | 本交付方原创 | MIT | 是 | 是 | 开发双进程启动脚本 |
| `reference/.env.example` | 本交付方原创 | MIT | 是 | 是 | 环境变量样例 |
| `reference/README.md` | 本交付方原创 | MIT | 是 | 是 | 参考解说明 |
| `reference/seed/sessions.json` | 本交付方原创（虚构数据） | MIT | 是 | 是 | 与 workspace 同源虚构种子 |
| `reference/seed/tracks.json` | 本交付方原创（虚构数据） | MIT | 是 | 是 | 与 workspace 同源虚构种子 |
| `verifier/check.sh` | 本交付方原创 | MIT | 是 | 是 | 黑盒验证编排：打包检查 + 正常/不完整/规避变体矩阵 |
| `verifier/assertions.js` | 本交付方原创 | MIT | 是 | 是 | 26 项断言（API/回归/性能/断点/交互/动态种子） |
| `verifier/summarize.mjs` | 本交付方原创 | MIT | 是 | 是 | 对照矩阵判定与未覆盖项统计 |
| `verifier/package.json` | 本交付方原创 | MIT | 是 | 是 | verifier 依赖声明 |
| `verifier/variants/alt-correct/*` | 本交付方原创 | MIT | 是 | 是 | 另一种独立正确实现（class store + resize 监听 + 非受控表单） |
| `verifier/variants/no-responsive/src/*` | 本交付方原创 | MIT | 是 | 是 | 去掉移动端断点与媒体查询的不完整变体（应 FAIL） |
| `verifier/reports/*` | 本交付方运行产物 | MIT | 是 | 是 | `check.sh` 生成的本次运行 JSON 报告（不入库） |

## 3. 运行时开源依赖（均为本地 npm 安装，不依赖外部 SaaS）

| 依赖 | 版本范围 | 许可证 | 来源 | 用途 |
|---|---|---|---|---|
| `react` / `react-dom` | `^18.3.1` | MIT | https://www.npmjs.com/package/react | 前端 UI |
| `vite` | `^5.4.2` | MIT | https://www.npmjs.com/package/vite | 前端构建与开发服务器 |
| `@vitejs/plugin-react` | `^4.3.1` | MIT | https://www.npmjs.com/package/@vitejs/plugin-react | Vite React 插件 |
| `express` | `^4.19.2` | MIT | https://www.npmjs.com/package/express | Node HTTP 服务与静态托管 |
| `playwright` | `^1.47.2` | Apache-2.0 | https://www.npmjs.com/package/playwright | verifier 无头浏览器跨端检查 |
| `acorn` / `acorn-jsx` | `^8.12.1` / `^5.3.2` | MIT | https://www.npmjs.com/package/acorn | verifier AST 静态扫描（配置无硬编码） |

## 4. 素材与凭证合规

- 无图片、音视频、字体或外部文案素材；CSS 仅使用系统字体栈（`Segoe UI`、`PingFang SC`、`Microsoft YaHei`、system-ui）。
- 仓库中不含真实账号、Cookie、Token、密钥或 `.env` 实际文件；`.env.example` 仅列出默认值。
- 所有测试输入（含 verifier 临时哨兵种子 `哨兵会话-9F3A` / `哨兵轨迹-9F3A`）均在运行时由 verifier 生成，可逐项比对。
