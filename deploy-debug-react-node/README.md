# 部署排障题 · React + Node（订单 19007）

一道可独立启动、可稳定复现的「React + Node·部署排障」评测题，含任务说明、初始 workspace、参考解、独立 verifier 与来源授权说明。

## 目录结构

```
deploy-debug-react-node/
├── README.md                 # 本文件
├── task.md                   # 任务说明（背景/复现/交付要求/约束）
├── workspace/                # 初始 workspace（含 3 个部署缺陷）
│   ├── client/               # React 18 + Vite 5（Vite 5.4.10）
│   ├── server/               # Express 4（4.21.2）
│   ├── nginx/default.conf    # nginx 1.24 反向代理配置
│   └── seed-data/sessions.json # 6 条虚构会话数据
├── reference-solution/       # 参考解（3 个 unified diff）
│   ├── server.patch
│   ├── nginx.patch
│   └── client.patch
├── verifier/                 # 独立 verifier（29 项检查）
│   ├── run.sh
│   ├── lib.mjs
│   ├── mock-proxy.mjs
│   ├── checks/{health,functional,recovery,regression}.{sh,mjs}
│   └── fixtures/             # verifier 自带的基线 workspace 与随机/虚构 seed 夹具
└── SOURCES-LICENSES.md       # 依赖版本、许可证、来源
```

## 快速开始

环境：Linux / Node.js ≥ 18.17（实测 v26.13.1）、npm ≥ 9（实测 11.20.0）；`--nginx` 模式额外需要 nginx 1.24（实测 1.24.0）。所有数据均由 `seed-data/sessions.json` 生成，无需数据库或外部服务。

```bash
# 1) 安装依赖（生成 node_modules，package-lock.json 已锁定）
cd deploy-debug-react-node/workspace/server && npm ci
cd ../client && npm ci

# 2) 运行 verifier（推荐 --local：无需 nginx，按 nginx 配置语义做 Node 反向代理）
cd ../../verifier && bash run.sh --local

# 3) 使用真实 nginx（可选）
bash run.sh --nginx

# 4) 对参考解运行（在临时副本应用 3 个 patch 后指定 --workspace）
cp -a workspace /tmp/ws-fixed
(cd /tmp/ws-fixed && for p in server nginx client; do patch -p1 < "$OLDPWD/reference-solution/$p.patch"; done)
bash run.sh --local --workspace /tmp/ws-fixed
```

`run.sh` 支持 `--workspace DIR` 对任意候选工作区评分；端口均为运行时动态分配，不依赖本机 3000/5173/8080 空闲。

## 初始缺陷（3 处耦合）

| # | 位置 | 缺陷 | 症状 |
|---|------|------|------|
| 1 | `workspace/server/app.js` | `app.get('*')` SPA 兜底注册在 `app.use('/api/sessions', ...)` 之前 | `/api/sessions` 被兜底拦截，返回 HTML 而非 JSON |
| 2 | `workspace/nginx/default.conf` | `proxy_pass` 指向 `127.0.0.1:3001`（应为 3000）；`proxy_read_timeout 1s` 短于约 1.5s 的慢查询 | 经 nginx 稳定 502；端口修正后每 3 次请求偶发 504（mock 与 nginx 标准行为；连接失败为 502） |
| 3 | `workspace/client/src/pages/*.jsx` | 未配置统一 API baseURL，请求 `/sessions` 落到 Vite origin | `/sessions` 404，页面无数据 |

## 验收标准逐条对应

| 验收标准 | 交付物 | 复核方式 |
|---|---|---|
| 1. 完整题目：任务说明、初始 workspace、参考解、verifier 齐全 | `task.md`、`workspace/`、`reference-solution/*.patch`、`verifier/` | `tests/deploy_debug/test_order_19007.py::test_acceptance1_complete_task_package_artifacts`、`::test_reference_patches_apply_cleanly` |
| 2. 环境能独立启动并稳定复现 | `workspace/server` + `workspace/client` + `verifier/checks/health.sh` | `::test_acceptance2_environment_starts_and_reproduces_defects`（5 次冷启动全 PASS；初始 workspace 14 项 FAIL 且退出码 1） |
| 3. verifier 独立设计、覆盖功能/回归/正确性/性能交互 | `verifier/checks/{health,functional,recovery,regression}.sh`（29 项，含 P95 阈值、client 构建/契约、恢复复跑） | `::test_acceptance3_verifier_independent_and_covers_all_groups`（参考解 29 passed / 0 failed；verifier 不含 `reference-solution` 引用） |
| 4. 不完整/规避实现不通过；不同正确实现通过 | `verifier/checks/regression.sh`（基线、三类变体、三类规避、规范实现、替代实现） | `::test_acceptance4_verifier_rejects_evasions_and_accepts_alt_correct` |
| 5. 来源与授权说明 | `SOURCES-LICENSES.md` | `::test_acceptance5_sources_and_licenses_cover_all_dependencies` |
| 交付正文要求：配置载体、无硬编码证明 | `scripts/static_scan_19007.py` + 环境变量/nginx config/client.js | `::test_static_scan_proves_configuration_not_hardcoded`、`::test_configuration_carriers_documented` |

## 配置与回滚

| 参数 | 载体 | 生效方式 | 默认/回滚值 |
|---|---|---|---|
| Node 监听端口 | `PORT` 环境变量（`server/app.js`） | 重启进程 | 默认 `3000`；回滚填 `3000` |
| 慢查询模拟 | `SLOW_EVERY` / `SLOW_LATENCY_MS`（`server/routes/sessions.js`） | 重启进程 | 默认 `3` / `1500`；回滚关闭填 `SLOW_EVERY=0` |
| nginx 监听/上游/超时 | `workspace/nginx/default.conf` | reload/restart nginx | 修复后 `listen 8080`、`http://127.0.0.1:3000`、`proxy_read_timeout 30s`；回滚为 `3001` / `1s` |
| 前端 API 前缀 | `workspace/client/src/api/client.js` 的 `baseURL`（经 `reference-solution/client.patch` 落盘） | 重新构建/重启 Vite | 默认 `/api`；回滚为空字符串（缺陷态） |

静态扫描命令（词法级 AST 等价扫描，验证服务端/前端源码无硬编码端口与绝对地址）：

```bash
python3 scripts/static_scan_19007.py <applied-or-fixed-workspace>
```

## 说明与偏差

- `proxy_read_timeout` 触发时 nginx 标准返回 504（非 502）；`proxy_pass` 端口错误/上游拒绝连接返回 502。两者都按网关错误处理，verifier 以「非 200」计数，修复后 10 次请求均返回 200。
- `--local` 模式用 `verifier/mock-proxy.mjs` 解析 `nginx/default.conf`（location/proxy_pass/proxy_read_timeout），行为与 nginx 一致（连接失败 502、读超时 504）；正式复核可用 `--nginx` 走真实 nginx 1.24。
- verifier 的 regression 检查使用自带的 `verifier/fixtures/baseline/` 初始工作区副本与独立变体实现，不读取 `reference-solution/`。

## 版本与环境（实测）

- 平台：Linux arm64（容器，Node v26.13.1、npm 11.20.0、nginx 1.24.0、Python 3.12.3）
- 依赖锁定：`workspace/server/package-lock.json`、`workspace/client/package-lock.json`
- 依赖组合：Express 4.21.2；React 18.3.1；ReactDOM 18.3.1；axios 1.7.7；Vite 5.4.10；@vitejs/plugin-react 4.3.3（许可证见 `SOURCES-LICENSES.md`）
