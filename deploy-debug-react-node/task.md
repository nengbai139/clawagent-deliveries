# 部署排障题：订单会话页加载 404 与 /api/sessions 偶发 502

## 背景

`workspace/` 是一个最小可运行的「订单会话」全栈应用：

- `client/`：React 18 + Vite 5 前端，会话列表页（`#/`）与会话详情页（`#/sessions/:id`），数据来自 Node API；
- `server/`：Express 4 API，提供 `GET /health`、`GET /api/sessions`、`GET /api/sessions/:id`，数据读自 `seed-data/sessions.json`（6 条虚构记录）；
- `nginx/default.conf`：反向代理配置，对外监听 `8080`；`/api/` 转发到 Node，`/` 转发到 Vite；
- `seed-data/sessions.json`：虚构业务数据。

应用「上线」后出现两类故障：

1. 前端会话列表/详情请求落到前端 origin（`/sessions`、`/sessions/:id`），拿不到 JSON，页面为空；
2. 经 nginx 访问 `/api/sessions` 不稳定：看到 502 网关错误；修掉一处后又出现偶发 502/504（大约每 3 个请求就有 1 个慢查询，耗时约 1.5s，请求被代理中断）。

## 复现步骤

前置：Node.js ≥ 18.17、npm ≥ 9；可选 nginx 1.24。

```bash
# 0) 安装依赖（在 deploy-debug-react-node/ 下）
(cd workspace/server && npm ci)
(cd workspace/client && npm ci)

# 1) 终端 A：启动 API（默认 127.0.0.1:3000，可用 PORT 覆盖）
(cd workspace/server && npm run dev)

# 2) 终端 B：启动前端（127.0.0.1:5173）
(cd workspace/client && npm run dev)

# 3) 终端 C：用 verifier 拉起整套环境（--nginx 用真实 nginx 加载 default.conf，
#    --local 用 Node mock 按同一配置转发；两者自动分配空闲端口）
(cd verifier && bash run.sh --nginx)   # 或 bash run.sh --local

# 4) 手工观察故障（nginx 按 default.conf 另包 http 块监听 8080 时）
curl -i http://127.0.0.1:3000/api/sessions   # 直连 API 正常返回 JSON
curl -i http://127.0.0.1:8080/api/sessions   # 经 nginx：502（端口/路由缺陷）
curl -i http://127.0.0.1:5173/sessions       # 前端 origin：404
```

也可以直接运行 verifier 查看初始失败项：

```bash
cd verifier && bash run.sh --local
```

## 交付要求

1. 修复全部导致上述故障的部署/代码缺陷，保证：
   - 经 nginx 的 `GET /api/sessions` 返回 `200` + JSON 数组（6 条记录，字段 `id/customer/status/createdAt`，与 `seed-data/sessions.json` 一致）；
   - `GET /api/sessions/:id` 返回对应记录，未知 id 返回 `404` JSON；
   - 前端列表与详情请求统一走同源 `/api` 前缀（经 nginx），不再落到前端 origin；
   - 连续 10 次 `GET /api/sessions`（含每第 3 次约 1.5s 的慢请求）全部 `200`，无 502/504。
2. 不得修改 `seed-data/sessions.json`，不得删除既有接口路径或改变响应字段。
3. 配置与参数需可追踪：Node 端口/慢查询参数走环境变量（`PORT`、`SLOW_EVERY`、`SLOW_LATENCY_MS`），nginx 监听端口、上游端口与超时写在 `nginx/default.conf`，前端 API 前缀集中在 `client/src/api/client.js`。
4. 不引入外部数据库、外部 API、真实账号或生产数据。

## 约束

- 仅使用 `workspace/` 内的前端、后端与 nginx 配置完成修复；
- 兼容 Node.js ≥ 18.17、npm ≥ 9、Express 4、React 18、Vite 5、nginx 1.24；
- 改动需保持 `client` 可构建（`npm run build`）；
- 不接受只修表层现象的规避方案（例如只精确放行 `/api/sessions` 列表而详情仍被兜底拦截、只改 nginx 不改路由顺序、写死绝对后端地址等）。

## 验收 / 自测

修复后在 `verifier/` 下执行：

```bash
bash run.sh --local
# 或本机有 nginx 时：
bash run.sh --nginx
```

全部 29 项 `[PASS]`、汇总 `0 failed` 且退出码为 0 视为完成。verifier 覆盖冷启动稳定性、功能与回归、恢复验证（含 P95 延迟阈值）以及规避/替代实现检查。

## 参考材料

- `workspace/`：初始缺陷工作区
- `reference-solution/`：三个参考补丁（`server.patch`、`nginx.patch`、`client.patch`）
- `verifier/`：独立 verifier
- `SOURCES-LICENSES.md`：依赖来源与许可证
