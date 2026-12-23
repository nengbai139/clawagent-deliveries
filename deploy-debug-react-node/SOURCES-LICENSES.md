# 来源与授权说明（订单 19007）

## 1. 数据与素材来源

- `workspace/seed-data/sessions.json` 的 6 条会话记录均为**虚构测试数据**，客户名带「（虚构）」后缀，无真实个人信息、真实生产数据或有效凭证。
- 题目源码（`workspace/`、`reference-solution/`、`verifier/`、`task.md`）为本单原创编写，授权用于 AI 模型训练、评测与改写加工。
- 运行时与测试不依赖任何外部账号、数据库、SSO、云服务或外部 API。

## 2. 运行时与开发依赖（直接依赖）

以下版本取自各 `package.json` 与 `npm ls --depth=0` / 已安装包元数据（2026-12-23 实测）：

### workspace/server

| 包名 | 版本 | 许可证 | 来源 |
|---|---|---|---|
| express | 4.21.2 | MIT | https://github.com/expressjs/express |

### workspace/client

| 包名 | 版本 | 许可证 | 来源 |
|---|---|---|---|
| react | 18.3.1 | MIT | https://github.com/facebook/react |
| react-dom | 18.3.1 | MIT | https://github.com/facebook/react |
| axios | 1.7.7 | MIT | https://github.com/axios/axios |
| vite | 5.4.10 | MIT | https://github.com/vitejs/vite |
| @vitejs/plugin-react | 4.3.3 | MIT | https://github.com/vitejs/vite-plugin-react |

间接依赖（transitive）以 `package-lock.json` 锁定版本，许可证均为 MIT / ISC / BSD-2-Clause / BSD-3-Clause / Apache-2.0 / Python-2.0 / CC0-1.0 等宽松开源许可证；可用 `npm ls --all` 复核。

### 工具链（非 npm 包，可选）

| 组件 | 实测版本 | 许可证 | 来源 |
|---|---|---|---|
| Node.js | v26.13.1（要求 ≥ 18.17） | MIT | https://github.com/nodejs/node |
| npm | 11.20.0（要求 ≥ 9） | Artistic-2.0 | https://github.com/npm/cli |
| nginx | 1.24.0（可选，`--local` 模式不需要） | BSD-2-Clause | https://nginx.org/ |

## 3. 复核方式

```bash
cd deploy-debug-react-node/workspace/server && npm ls --depth=0
cd deploy-debug-react-node/workspace/client && npm ls --depth=0
```

实测输出：

```text
deploy-debug-server@0.1.0 .../workspace/server
└── express@4.21.2

deploy-debug-client@0.1.0 .../workspace/client
├── @vitejs/plugin-react@4.3.3
├── axios@1.7.7
├── react-dom@18.3.1
├── react@18.3.1
└── vite@5.4.10
```

全部直接依赖均已列入上表；无未列明的运行时依赖。
