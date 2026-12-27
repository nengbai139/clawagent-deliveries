# 用户轨迹采集与查询 · React + Node 接口联调（专家题）

一道完整的「React + Node·接口联调」编程题：给定一个带缺口的初始 workspace（Express + SQLite/sql.js 服务端 + React/Vite 前端），
答题者需补齐事件上报的幂等、轨迹查询的分页与限流、以及前端表单/查询/错误态的接口联调。
交付包包含**任务说明**、**初始 workspace**、**参考解**、**独立 verifier** 与**来源授权表**。

## 目录结构

```text
user-trajectory-api/
├── README.md                  # 本文件：题目说明、启动方式、验收入口
├── requirements/brief.md      # 需求说明：接口契约、错误模型、配置、缺口与页面 data-testid 契约
├── LICENSE.sources.md         # 来源与授权说明（自建素材 + 第三方依赖许可证）
├── workspace/                 # 初始 workspace（含 4 处 TODO 缺口，待答题者补齐）
│   ├── package.json           # 汇总脚本：install:all / seed / start:server / start:client / verify
│   ├── server/                # Node 服务端骨架（Express + SQLite/sql.js）
│   └── client/                # React 前端骨架（React 18 + Vite）
├── solution/                  # 参考解（完整实现）
│   ├── server/
│   └── client/
└── verifier/                  # 独立 verifier
    ├── verify.sh              # 验收入口（可指定 --target solution|workspace|alternate）
    ├── run_cases.mjs          # 启动被测服务、执行 15 个固定场景 + 性能 + 前端交互断言
    ├── frontend_check.mjs     # React 页面交互断言（esbuild + jsdom）
    ├── cases.json             # 15 个固定场景定义
    ├── selfcheck.sh           # 验收标准 4 自证：solution 过、workspace 败、alternate 过
    ├── docs_check.mjs         # 验收标准 1/5 静态检查（交付物齐全、来源授权、配置口径）
    ├── fixtures/alternate/    # 另一份独立正确实现（与参考解解耦）
    └── report.md              # 最近一次实际运行生成的验收报告
```

## 环境要求

- Node.js >= 18、npm >= 9（本包实测环境：Node v26.13.1、npm 11.20.0、Linux arm64）
- 无需外部数据库/网络账号/密钥；数据库为本地 SQLite 文件（sql.js，纯 WASM，无原生编译依赖）
- 依赖版本：Express `^4.22.3`、sql.js `^1.17.0`、React `^18.3.1`、Vite `^5.4.21`、esbuild `^0.21.5`、jsdom `^25.0.1`

## 快速开始（干净环境）

```bash
cd user-trajectory-api

# 1) 安装依赖（workspace/server 与 workspace/client；verify.sh 在 node_modules 缺失时也会自动安装）
npm install --prefix workspace/server --no-audit --no-fund
npm install --prefix workspace/client --no-audit --no-fund

# 2) 生成虚构种子数据（可选；verifier 每次使用独立临时 SQLite 文件，不依赖此步）
npm --prefix workspace/server run seed

# 3) 启动后端（默认端口 3000，监听 127.0.0.1；可用 PORT / HOST / API_TOKEN / DATABASE_PATH 覆盖）
#    solution/ 复用 workspace/server 已安装的依赖（verify.sh 同样通过 NODE_PATH 解析）；端口被占用时用 PORT 覆盖
NODE_PATH="$PWD/workspace/server/node_modules" npm --prefix solution/server start
# 另一终端启动前端（默认端口 5173；VITE_API_BASE 指向后端地址，构建期注入）
#    首次需安装 solution/client 自身依赖；如需换端口用 VITE_PORT 覆盖
npm install --prefix solution/client --no-audit --no-fund
VITE_API_BASE=http://localhost:3000 VITE_API_TOKEN=dev-token npm --prefix solution/client run dev

# 4) 一键验收（使用随机空闲端口 + 临时 SQLite + 随机 token，不会占用 3000/5173）
bash verifier/verify.sh --target solution   # 参考解：15/15 PASS，退出码 0
bash verifier/verify.sh --target workspace  # 初始缺口实现：预期 FAIL，退出码非 0
bash verifier/selfcheck.sh                  # 同时验证 solution/workspace/alternate
```

> 端口说明：手工启动默认后端 `http://localhost:3000`、前端 `http://localhost:5173`（与 `VITE_API_BASE` 默认值一致）。
> `verifier/verify.sh` 会自动选择随机空闲端口并通过 `PORT` 注入被测服务，因此评审机器端口被占用也能运行。

## 鉴权方式

- 除 `GET /health` 外，所有 `/api/*` 接口要求 `Authorization: Bearer <API_TOKEN>`。
- 默认 `API_TOKEN=dev-token`（仅本地开发默认值）；verifier 启动被测服务时通过环境变量注入随机 `API_TOKEN`。
- 缺失或错误的令牌返回 `401 { "error": { "code": "unauthorized" } }`。

## 接口一览

详见 `requirements/brief.md`。

| 方法 | 路径 | 鉴权 | 说明 |
|---|---|---|---|
| GET | `/health` | 否 | 健康检查，`200 { "status": "ok" }` |
| POST | `/api/events` | 是 | 事件上报，字段校验、时间戳归一化、按 `eventId` 幂等（201/200/409/400） |
| GET | `/api/trajectory/:userId` | 是 | 轨迹查询，`page`/`pageSize` 分页（1..100）+ 每用户每 60 秒 10 次限流（429 + `Retry-After`） |

## 验收标准 ↔ 证据

| 验收标准 | 对应交付物 | 验证方式 |
|---|---|---|
| 1. 任务说明、初始 workspace、参考解、verifier 齐全 | `README.md`、`requirements/brief.md`、`workspace/`、`solution/`、`verifier/` | 目录树与本文件「目录结构」逐项比对 |
| 2. 环境能独立启动并稳定复现 | `workspace/server`、`workspace/client`、`verifier/verify.sh` | 仅需 Node + npm，`npm install` 后执行 `bash verifier/verify.sh` |
| 3. verifier 独立复核，覆盖功能/回归/正确性/性能/交互 | `verifier/cases.json`（15 个固定场景）、`verifier/run_cases.mjs`、`verifier/frontend_check.mjs`、`verifier/report.md` | `bash verifier/verify.sh --target solution`，查看 `verifier/report.md` |
| 4. 不完整实现不通过；不同正确实现均通过 | `verifier/selfcheck.sh`、`workspace/`（缺口实现）、`verifier/fixtures/alternate/`（另一正确实现） | `bash verifier/selfcheck.sh`：solution=0、workspace≠0、alternate=0 |
| 5. 附来源与授权说明 | `LICENSE.sources.md` | 逐项核对自建素材与第三方依赖许可证 |

> 更完整的运行记录与订单级验收表见仓库 `docs/orders/19069.md`。

## 配置与回滚

| 环境变量 | 默认值 | 作用 | 回滚方式 |
|---|---|---|---|
| `PORT` | `3000` | 后端监听端口 | 取消设置即回到 3000 |
| `HOST` | `127.0.0.1` | 后端监听地址 | 取消设置即回到 127.0.0.1 |
| `API_TOKEN` | `dev-token` | Bearer 鉴权令牌 | 取消设置即回到 `dev-token` |
| `DATABASE_PATH` | `solution/server/data/trajectory.sqlite` | SQLite 文件路径 | 取消设置即回到默认路径 |
| `RATE_LIMIT_MAX` | `10` | 限流窗口内最大请求数 | 取消设置即回到 10 |
| `RATE_LIMIT_WINDOW_MS` | `60000` | 限流窗口毫秒数 | 取消设置即回到 60000 |
| `VITE_API_BASE` | `http://localhost:3000` | 前端请求 API 基地址 | 取消设置即回到默认值 |
| `VITE_API_TOKEN` | `dev-token` | 前端携带的 Bearer 令牌 | 取消设置即回到 `dev-token` |
| `VITE_PORT` | `5173` | Vite 开发服务器端口 | 取消设置即回到 5173 |

## 数据来源

全部测试数据均为虚构：`seed-user-1..3` / `seed-u1-001` 等种子事件与
`{{runId}}-*` 运行时占位替换数据，由 `seed.js` 与 `verifier/cases.json` 生成，不含真实用户数据、凭证或隐私字段。