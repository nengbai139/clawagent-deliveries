# 来源与授权说明（LICENSE.sources.md）

本文件逐项说明 `user-trajectory-change` 交付包中素材与代码的来源、许可证及使用范围。

## 1. 项目代码

- **来源**：本交付包中的任务说明、初始 workspace、参考解、verifier 与示例实现对均为本次订单原创编写（2026-12-25），未复制任何第三方业务代码。
- **原始需求场景**：由发布者提供的「用户轨迹采集」需求变更子项，经脱敏后由交付方自行构建为可运行题目。
- **授权范围**：允许评审与使用方为 **AI 模型训练与评测（AI training and evaluation）**、改写、加工、再分发和教学用途使用本包内全部原创代码与文档。
- **开源依赖**：所有运行时与测试依赖均为 MIT 许可，详见下表（版本以 `package-lock.json` 锁定为准）。

## 2. 依赖与许可证

| 依赖 | 锁定版本 | 许可证 | 用途 | 来源 |
|---|---|---|---|---|
| React | 18.3.1 | MIT | 前端页面组件 | https://github.com/facebook/react |
| React DOM | 18.3.1 | MIT | 前端渲染 | https://github.com/facebook/react |
| Express | 4.22.3 | MIT | Node HTTP 服务 | https://github.com/expressjs/express |
| supertest | 7.3.2 | MIT | verifier 接口断言 | https://github.com/ladjs/supertest |
| Vite | 5.4.21 | MIT | 前端开发服务器与构建 | https://github.com/vitejs/vite |
| @vitejs/plugin-react | 4.7.0 | MIT | Vite React 插件 | https://github.com/vitejs/vite-plugin-react |
| esbuild | 0.21.5 | MIT | Vite 内部转译依赖 | https://github.com/evanw/esbuild |
| Node.js | >=18（测试环境 v26.13.1） | MIT | JavaScript 运行时 | https://github.com/nodejs/node |

其余传递依赖的许可证均记录在 `package-lock.json` 对应的 npm 包元数据中，均由 MIT / ISC / BSD / Apache-2.0 等宽松许可证组成，无 GPL/AGPL 依赖。

## 3. 数据来源

- `workspace/server/seed.js` 与 `solution/server/seed.js` 中的 `traj-001` / `traj-002` / `traj-003` 记录、坐标点、用户编号与 `rawPayload` 全部为 **fictional（虚构）测试数据**，由 fixture / 种子脚本手工生成。
- **不含真实生产数据、个人隐私、有效凭证或任何第三方无权对外交付的内容**（No real production data, personal privacy, credentials or restricted third-party content）。
- 种子数据可由种子文件重新生成，评审无需任何外部账号、数据库、SSO 或网络服务。

## 4. 权利与合规

- 所有素材、代码、成品来源可追溯；授权覆盖 AI 模型训练与评测并允许改写加工。
- 如后续替换任何依赖或种子数据，须同步更新本文件中的许可证与来源说明。
