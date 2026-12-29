# B5 微信小程序 · 会员等级查询接口联调（困难）

## 任务说明

某会员运营后台已有 SQLite 会员表与本地令牌服务，小程序端已有「输入 openid → 查询等级」的页面骨架，
但页面到后端接口的联调存在 4 类缺陷。请在不引入外部网络、真实 AppID 或真实用户数据的前提下完成修复：

1. **修复小程序页面跳转与请求路径参数**：`pages/member/member.js` 的 `onQuery` 跳转
   `pages/level/level` 时必须携带 `?openid=<encodeURIComponent(openid)>`；
   `pages/level/level.js` 通过 `utils/request.js` 调用 `GET /level?openid=...&page=1&size=10`。
2. **补齐 Bearer 令牌鉴权**：`GET /level` 与 `POST /sync` 必须校验
   `Authorization: Bearer <token>`；令牌由本地 `POST /auth/token` 签发（`server/auth.py`，无外部鉴权）。
   错误码：
   - 缺少/非 Bearer 头 ⇒ `401 {"detail":{"code":"unauthenticated",...}}`；
   - 签名非法/过期 ⇒ `401 {"detail":{"code":"invalid_token",...}}`。
3. **实现会员等级查询分页**：
   - `GET /level` 参数：`openid` 可选（非空时精确过滤，空/缺省返回全部）、
     `page` 默认 1 且 ≥1、`size` 默认 10 且 1..50（`size=50` 合法，`size=51` 非法）；
   - 非法参数 ⇒ `400 {"detail":{"code":"invalid_request",...}}`；
   - 排序：`points DESC, id ASC`；
   - 响应：`{"items":[{id,openid,level,points,updated_at}],"page","size","total","total_pages","has_next"}`；
     `total=0` 时 `total_pages=0`、`has_next=false`；未知 openid 返回 200 空列表。
4. **处理重复提交（幂等）**：
   - `POST /sync` 必填请求头 `Idempotency-Key`（1..128 字符），缺失/空白 ⇒
     `400 {"detail":{"code":"idempotency_key_required",...}}`；
   - 请求体 `{"openid","level","points"}`：`openid` 必填 ≤64、`level` 必填 ≤32、
     `points` 非负整数（布尔/字符串/负数非法 ⇒ `400 invalid_request`）；
   - 同 key + 同载荷（忽略 JSON 键顺序）⇒ 重放首次响应（`replayed=true`，会员数据不再改写）；
   - 同 key + 不同载荷 ⇒ `409 {"detail":{"code":"idempotency_key_conflict",...}}`；
   - 新 key ⇒ upsert（同 openid 更新同一行，不产生重复行），响应
     `{"status":"synced","member":{...},"replayed":false,"created":bool}`；
   - 幂等记录落库到 `idempotency_keys(key PRIMARY KEY, request_hash, status_code, response_json, created_at)`。

## 初始 workspace

- `workspace/server/`：`app.py`（FastAPI 入口 + `/health` + `/auth/token`）、`db.py`（SQLite + 迁移）、
  `auth.py`（本地 HMAC 令牌）、`member_api.py`（**含缺陷：无鉴权、分页恒空、无幂等**）、`init_db.sql`。
- `workspace/migrations/V1__init.sql`：`members(id, openid, level, points, updated_at)` + 7 条虚构种子数据。
- `workspace/miniprogram/`：`app.js`、`app.json`、`utils/request.js`（**缺 Authorization**）、
  `pages/member/member.{js,wxml,wxss}`（**跳转缺 openid**）、`pages/level/level.{js,wxml,wxss}`。
- `reference_solution/`：需要覆盖到 `workspace/` 的参考解文件（`server/member_api.py`、`server/auth.py`、
  `migrations/V2__idempotency_keys.sql`、`miniprogram/utils/request.js`、`miniprogram/pages/member/member.js`）。
- `verifier/`：`mock_client.py`（HTTP 直连 + 页面模拟）、`checks.py`（7 条检查）、`run.py`（汇总评分）。
- `test/`：`api_test.py`、`ui_bridge_test.py`、`mutation_test.py`。

## 启动与判分

```bash
# 依赖：Python 3.11+；无 npm 依赖；无需外部网络
pip install -r requirements.txt

# 启动初始 workspace（端口 8000）
cd workspace && python server/app.py
# 健康检查固定 JSON：{"status":"ok","service":"b5-member-api"}
curl -s http://127.0.0.1:8000/health

# 评估参考解 / 初始 workspace（在 b5_wx_api_11702/ 下）
python verifier/run.py --candidate reference_solution --verbose
python verifier/run.py --candidate workspace

# pytest 入口：7 条检查
pytest verifier/ -v --tb=short
pytest test/ -v --tb=short
```

候选解目录约定：`verifier/mock_client.py::materialize_candidate` 先把 `workspace/` 复制到临时目录，
再把 `--candidate` 目录（默认 `reference_solution`）同名文件叠加；`--candidate workspace` 即空提交。
环境变量：`B5_HOST`（默认 `127.0.0.1`）、`B5_PORT`（默认 `8000`）、`B5_DB_PATH`（默认
`workspace/b5_members.db`）、`B5_TOKEN_SECRET`（默认 `dev-only-secret-change-me`）、
`B5_TOKEN_TTL_SECONDS`（默认 `3600`）、`B5_LOG_LEVEL`（默认 `warning`）、`B5_CANDIDATE_DIR`（verifier 候选项）。

## 判分规则

- 7 条检查：1 环境启动/性能 + 4 功能（鉴权、分页、幂等、界面联调）+ 2 回归用例（合并在 check 6）+ 1 变异杀死率；
- 每条独立 PASS/FAIL，**全部 7 条通过才计 100 分，任一失败计 0 分**（空提交 0 分、参考解 100 分）；
- 性能口径：3 轮 × 30 请求，每轮取中位耗时，P95 取全部样本升序第 95 百分位，错误率 ≤ 0.1%；
  阈值：中位 ≤ 1000ms、P95 ≤ 2000ms；
- 变异杀死率：对参考解注入 5 个缺陷（去鉴权、分页空、去幂等、前端丢 openid、前端丢 Authorization），
  要求 5/5 被对应检查杀死（1.00）。

## 里程碑与依赖图

1. M1（0.6 天）：建表/种子数据/`TASK.md` 与初始 workspace 骨架。
2. M2（0.9 天）：参考解（鉴权、分页、幂等、页面跳转）与 verifier/mock 客户端。
3. M3（0.5 天）：7 条检查跑通，按口径调阈值与变异测试。
4. M4（0.4 天）：SOURCES/LICENSE/README 与全量复跑。

```mermaid
flowchart LR
    A[workspace/server/db.py + V1__init.sql] --> B[member_api.py 参考解]
    A --> C[auth.py /auth/token]
    B --> D[verifier/checks.py 7 条检查]
    C --> D
    E[miniprogram 页面 + request.js] --> D
    D --> F[test/ 功能与回归]
    D --> G[test/mutation_test.py 变异]
```
