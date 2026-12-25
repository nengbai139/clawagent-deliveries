# 用户轨迹采集 · React + Node 需求变更题

一道完整的「React + Node·需求变更」工程题：从零构建脱敏的「用户轨迹采集」场景，包含任务说明、初始 workspace、参考解与独立 verifier。

- **任务说明**：本文件 + [`requirements/brief.md`](requirements/brief.md)
- **初始 workspace**：`workspace/`（需求变更前状态）
- **参考解**：`solution/`（达成两轮需求变更；说明见 [`solution/README.solution.md`](solution/README.solution.md)）
- **verifier**：`verifier/`（`func.test.js` / `regression.test.js` / `perf.test.js` / `verify.sh`）
- **来源与授权**：[`LICENSE.sources.md`](LICENSE.sources.md)

## 1. 目录结构

```text
user-trajectory-change/
├── README.md
├── package.json / package-lock.json     # 根级锁定依赖与启动/构建/审计脚本
├── requirements/brief.md                # 场景、两轮变更需求、接口契约与边界
├── workspace/                           # 初始 workspace（保留模块关系与业务数据）
│   ├── client/ (App.jsx, TrajectoryList.jsx, api.js, main.jsx, index.html, styles.css, vite.config.js)
│   ├── server/ (index.js, trajectoryStore.js, seed.js)
│   └── package.json
├── solution/                            # 参考解（达成两轮变更）
│   ├── client/ ...
│   ├── server/ ...
│   └── README.solution.md
├── verifier/
│   ├── verify.sh                        # 验收入口（启动被测服务 + 汇总 3 个测试文件）
│   ├── func.test.js                     # 功能：截断、掩码、隐藏字段、校验、错误码、交付物结构
│   ├── regression.test.js               # 回归：旧字段/状态码、只传 truncate、规则不变量、无补造
│   └── perf.test.js                     # 性能：3 轮 GET，P95 中位数 + 错误率
├── examples/
│   ├── alt/server/index.js              # 另一份独立正确实现（证明 verifier 无实现耦合）
│   └── evasion/server/index.js          # 写死响应的规避测试实现（必须判不通过）
├── scripts/
│   ├── start.mjs                        # 同时启动后端与 Vite 前端
│   └── audit_config.mjs                 # 静态配置审计（端口/阈值/轮数非硬编码）
└── LICENSE.sources.md
```

## 2. 环境与版本

- **Node.js** >= 18（实测 `v26.13.1`）；**npm** >= 9（实测 `11.20.0`）；Linux x86_64。
- **运行时依赖**（由 `package-lock.json` 锁定）：`express@4.22.3`、`react@18.3.1`、`react-dom@18.3.1`、`supertest@7.3.2`。
- **开发依赖**：`vite@5.4.21`、`@vitejs/plugin-react@4.7.0`。
- 无需数据库、账号、SSO 或外部网络服务；数据全部为虚构种子。

## 3. 快速开始

在 `user-trajectory-change/` 目录下执行：

```bash
npm ci
npm start
```

`npm start` 默认启动**参考解**：

- 后端 API：`http://127.0.0.1:3100`（`PORT` 可覆盖）
- 前端 Vite：`http://127.0.0.1:5173`（`CLIENT_PORT` 可覆盖，`/api` 代理到后端）

启动初始 workspace（观察需求变更前的行为）：

```bash
npm run start:workspace
```

仅启动后端（不启前端）：`NO_CLIENT=1 npm start`。

## 4. 运行 verifier

```bash
# 默认对参考解执行 3 轮全量验证（每轮依次跑 3 个测试文件）
bash verifier/verify.sh

# 只看一轮完整 TAP 明细
VERIFY_ROUNDS=1 VERBOSE=1 bash verifier/verify.sh

# 对初始 workspace（不完整实现）执行：应失败
TARGET_DIR=workspace bash verifier/verify.sh

# 对另一份独立正确实现执行：应通过
TARGET_DIR=examples/alt bash verifier/verify.sh

# 对写死响应的规避实现执行：应失败
TARGET_DIR=examples/evasion bash verifier/verify.sh
```

如果 `http://127.0.0.1:3100` 上已有服务在运行（例如先执行了 `npm start`），`verify.sh` 会复用该服务；否则会按 `TARGET_DIR` 自行启动被测服务并在结束时清理。
默认端口 `3100`（`PORT` 可覆盖），与上面文档中的连接串一致。

## 5. 参数 / 配置与回滚

| 参数 | 载体 | 默认值 | 生效方式 | 回滚值 |
|---|---|---|---|---|
| 后端端口 | 环境变量 `PORT` | `3100` | 重启服务 | `PORT=3100` |
| 后端监听地址 | 环境变量 `HOST` | `127.0.0.1`（`start.mjs`）/ `0.0.0.0`（直接 `node server/index.js`） | 重启服务 | `HOST=127.0.0.1` |
| 前端端口 | 环境变量 `CLIENT_PORT` | `5173` | 重启 `npm start` | `CLIENT_PORT=5173` |
| 前端 API 代理目标 | 环境变量 `VITE_API_TARGET` | `http://127.0.0.1:3100` | 重启前端 | 默认值 |
| 被验收目标 | 环境变量 `TARGET_DIR`（或 `start.mjs` 参数） | `solution` | 下次执行 `verify.sh` | `TARGET_DIR=solution` |
| verifier 轮数 | 环境变量 `VERIFY_ROUNDS` | `3` | 下次执行 `verify.sh` | `VERIFY_ROUNDS=3` |
| 性能 P95 阈值 | 环境变量 `PERF_P95_MS` | `250`（毫秒） | 下次执行 `verify.sh` | `PERF_P95_MS=250` |
| 截断长度 | 运行时 `PATCH /api/trajectory/rule` 的 `truncate` | `30` | 立即生效，无需重启 | `PATCH {"truncate":30}` |
| 掩码开关 | 运行时 `PATCH /api/trajectory/rule` 的 `mask` | `0` | 立即生效，无需重启 | `PATCH {"mask":0}` |

静态配置审计（确认端口/阈值/轮数读取环境变量、截断使用运行时规则、客户端无硬编码规则）：

```bash
npm run audit:config
```

## 6. 前端构建（可选验证）

```bash
npm run build:client
```

产物输出到 `dist/solution-client` 与 `dist/workspace-client`（不入库）。

## 7. 验收标准对应

| 标准 | 对应文件 / 测试 |
|---|---|
| 1. 完整题目：任务说明、初始 workspace、参考解、verifier | `README.md`、`requirements/brief.md`、`workspace/`、`solution/`、`verifier/`；`verifier/func.test.js::test_deliverable_contains_task_workspace_solution_verifier` |
| 2. 环境独立启动并稳定复现 | `package.json` + `package-lock.json`、`scripts/start.mjs`、`verifier/verify.sh`；`verifier/regression.test.js::test_rule_change_does_not_mutate_stored_records`、`verifier/perf.test.js::test_get_p95_within_threshold_with_zero_errors_across_three_rounds` |
| 3. verifier 独立设计，覆盖功能/回归/正确性/性能 | `verifier/func.test.js`（截断/掩码/隐藏/校验/错误码）、`verifier/regression.test.js`（旧字段与兼容）、`verifier/perf.test.js`（P95 + 错误率） |
| 4. 不完整实现与规避测试不通过；不同正确实现均通过 | `workspace/` 与 `examples/evasion/` 跑 `verify.sh` 失败；`examples/alt/` 跑 `verify.sh` 通过；断言只基于 HTTP 行为 |
| 5. 附来源与授权说明 | `LICENSE.sources.md`；`verifier/func.test.js::test_license_declares_sources_and_fictional_data` |

## 8. 验收入口与口径

- `verifier/verify.sh` 依次执行 `func.test.js` → `regression.test.js` → `perf.test.js`，任一条失败即退出非零并输出 `VERIFY FAIL`；全部通过输出 `3 files, N tests, 0 failures` 与 `VERIFY PASS`。
- 每轮全量跑 3 次取中位数口径；性能 P95 = 升序排列后第 `ceil(0.95 × N)` 个响应时间；错误率 = 非 2xx 响应数 / 总请求数。
- 字段截断阈值以字符计、空格也计入字符；掩码按 `rule.mask` 与记录的 `mask` 字段值 1/0 判定，非 0/1 历史值原样保留。
