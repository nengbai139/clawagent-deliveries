# B5 重构迁移题：会籍积分旧表迁移到新表并保持 API 兼容

技术栈：React 18 + Vite 5 · Node.js（Express 4）· PostgreSQL 14+（pg 8）。

## 1. 任务说明

现有会员系统把积分存在旧表 `legacy_membership` 中，前端页面通过
`GET /api/v1/membership/points?legacy_id=<id>` 读取积分。现在要求把数据迁移到新表
`membership`，同时保持现有 HTTP 接口的字段兼容，并补齐并发扣减能力。

初始工作区 (`starter/`) 只有旧表与旧接口，可以独立启动；迁移脚本是空的。
参考解 (`solution/`) 给出完整迁移、触发器、接口与并发扣减实现。
验证器 (`verify/check.sh`) 在全新空库上独立运行全部检查。

### 旧表 `legacy_membership`

| 列 | 类型 | 约束 |
|---|---|---|
| `legacy_id` | `INTEGER` | 主键 |
| `member_name` | `VARCHAR(80)` | `NOT NULL` |
| `total_points` | `INTEGER` | `NOT NULL CHECK (total_points >= 0)` |
| `tier` | `VARCHAR(20)` | `NOT NULL` |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` |

初始数据为 12 条虚构种子数据（`starter/db/schema.sql`），其中 `legacy_id=12` 的
`total_points=1`，用于并发扣减验收。

### 目标表 `membership`

| 列 | 类型 | 约束 |
|---|---|---|
| `id` | `BIGSERIAL` | 主键 |
| `legacy_id` | `INTEGER` | `NOT NULL UNIQUE` |
| `display_name` | `VARCHAR(80)` | `NOT NULL` |
| `total_points` | `INTEGER` | `NOT NULL CHECK (total_points >= 0)` |
| `tier` | `VARCHAR(20)` | `NOT NULL` |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` |

## 2. HTTP 接口契约

| 方法与路径 | 说明 | 成功响应 | 错误 |
|---|---|---|---|
| `GET /api/v1/membership/points?legacy_id=<正整数>` | 查询单个会员积分，数据源必须是新表 `membership` | `200 {"legacy_id": 1, "total_points": 120}` | 参数缺失/非正整数 → `400`；不存在 → `404` |
| `POST /api/v1/membership/points/deduct` | JSON 请求体 `{"legacy_id": 12, "amount": 1}`，扣减积分 | `200 {"legacy_id": 12, "total_points": 0}` | 余额不足 → `409`；不存在 → `404`；参数非法 → `400` |
| `GET /health` | 存活检查 | `200 {"ok": true}` | — |

并发扣减要求：5 个并发请求同时对 `total_points=1` 的会员各扣 1 分，必须且只能
有 1 个请求成功，其余 4 个返回 `409`，最终余额为 `0`。

## 3. 迁移要求

- `db/migrate-up.sql`：创建 `membership` 表（`legacy_id` 唯一约束）、从
  `legacy_membership` 迁移全部 12 行并保留 `updated_at`；重复插入同一 `legacy_id`
  必须被唯一约束拒绝。
- `db/fix-trigger.sql`：创建触发器，使 `membership` 的 `UPDATE` 自动刷新
  `updated_at`，并拒绝负积分。
- `db/migrate-down.sql`：按 `legacy_id` 把 `membership` 当前值回写到
  `legacy_membership`，然后清空/移除新表；回滚后 `legacy_membership` 保留 12 行且
  能体现回写值，新表不存在或为 0 行。

## 4. 目录结构

| 路径 | 内容 |
|---|---|
| `starter/` | 初始 workspace：React 页面 + Node 旧接口读 `legacy_membership`；12 条虚构种子；空白迁移模板 |
| `solution/` | 参考解：`db/migrate-up.sql`、`db/migrate-down.sql`、`db/fix-trigger.sql`、`src/api.js`、`src/deduct.js` 与可运行前端 |
| `verify/check.sh` | 独立 verifier：空库迁移、回滚、接口字段、非法参数、并发扣减、P95、前端构建、starter 基线 |
| `verify/test_verifier.sh` | verifier 自检：参考解 PASS、缺唯一约束 FAIL、无行锁 FAIL、等价实现 PASS |
| `LICENSES.md` | 来源与授权说明 |

## 5. 快速开始

### 5.1 启动数据库

```bash
cd b5-membership-migration
docker compose up -d db   # PostgreSQL，宿主机端口 5433
```

默认连接串：`postgres://postgres:postgres@127.0.0.1:5433/membership`。
可通过 `PGHOST`/`PGPORT`/`PGUSER`/`PGPASSWORD` 覆盖。若本机没有 Docker，
`verify/check.sh` 会自动尝试已运行的 PostgreSQL（5433）或在有 `initdb` 时启动临时实例。

### 5.2 跑验证器（全新空库）

```bash
bash verify/check.sh
```

验证器会创建独立数据库 `b5_verify` 并重新建表，不依赖本地缓存数据。

### 5.3 手动启动 starter / solution

```bash
# starter（旧架构基线）
cd starter
npm ci
DATABASE_URL=postgres://postgres:postgres@127.0.0.1:5433/membership npm run seed
DATABASE_URL=postgres://postgres:postgres@127.0.0.1:5433/membership npm run dev
# 浏览器打开 http://127.0.0.1:5173 ，API 在 3000 端口

# solution（参考解）
cd ../solution
npm ci
DATABASE_URL=postgres://postgres:postgres@127.0.0.1:5433/membership npm run seed
DATABASE_URL=postgres://postgres:postgres@127.0.0.1:5433/membership npm run dev
```

环境变量：`DATABASE_URL`（必填/有默认值）、`PORT`（默认 `3000`）。
`npm run seed` 在 solution 中会依次执行建旧表/种子、`migrate-up.sql`、`fix-trigger.sql`。
回滚：`npm run migrate:down`（等价于执行 `solution/db/migrate-down.sql`）。

## 6. 验收标准 ↔ 检查项

| 验收标准 | 对应实现/检查 |
|---|---|
| 1. 完整四件套（任务说明、starter、solution、verifier） | 本 README、`starter/`、`solution/`、`verify/check.sh` |
| 2. 环境独立启动并稳定复现 | `verify/check.sh` 的 `starter-baseline`、`ui-build`；`npm ci && npm run seed && npm run dev` |
| 3. verifier 独立设计，覆盖功能/回归/正确性/性能/交互 | `migration-up`、`migration-down`、`api-single-200`、`api-invalid-400`、`concurrent-lock`、`p95-latency`、`ui-build` |
| 4. 不完整实现/规避失败，等价正确实现通过 | `verify/test_verifier.sh` 对 bad-no-unique、bad-no-lock、equivalent 三种变体的断言 |
| 5. 来源与授权说明 | `LICENSES.md`（代码自写、种子全部虚构、无第三方嵌入代码） |
