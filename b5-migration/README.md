# B5 重构迁移：会籍模块（React + Node）

## 任务说明

某会员系统的「会籍模块」是旧实现：`workspace/` 下用 Express 暴露只读
`GET /api/members`，数据来自 SQLite `members` 单表（`tier` / `status` 直接存字符串），
前端是 React 函数组件的非受控列表，只展示旧字段。

本任务要求把这个模块重构迁移到新结构，并保持旧业务查询与旧接口兼容：

1. **数据库迁移**：新增 `membership_tier` 与 `membership_status` 两张映射表，
   每张表 `member_id` 唯一；把 `members.tier/status` 规范化成
   `tier_code/status_code`（旧值大写），同时**原样保留**旧字段快照
   `legacy_tier/legacy_status/snapshot_email/snapshot_remark/snapshot_joined_at`。
   旧记录缺失可选字段（`email` / `remark` 为 `NULL`）时，迁移后必须仍为 `NULL`，
   不得补造成空串或占位值。
2. **迁移脚本**：提供 `up.sql` / `down.sql` 与运行器，支持空库、幂等重跑、
   事务边界（`BEGIN IMMEDIATE` 写锁 + 失败整体回滚）、`UNIQUE(member_id)`、
   `CHECK` 与 `FOREIGN KEY` 约束；`down` 后可无损回到旧结构。
3. **迁移后服务端**：`GET /api/members` 同时返回旧字段与迁移新字段
   （`tierCode` / `statusCode` / `legacyTier` / `legacyStatus`）；
   提供 `POST /api/members`（受控字段校验、写两张映射表）、
   `POST /api/migrations/run`、`GET /api/migrations/status`、
   `GET /api/members/compare`（迁移前后一致率）。
4. **迁移后前端**：React 函数组件 + 受控表单（`value` + `onChange`），
   提交后触发迁移脚本并展示迁移前后对比。
5. **回归**：旧 `workspace/` 接口在迁移后的库上仍返回完全相同的 100 行旧字段。

> 所有业务数据均为虚构测试数据，来源与许可证见 `LICENSE.sources.md`。

## 目录结构

```text
b5-migration/
├── package.json / package-lock.json   # 安装与验收入口（根目录 npm install）
├── README.md                          # 本文件：任务说明、启动、验收、迁移判据
├── LICENSE.sources.md                 # 逐文件来源/许可证/可改写与训练说明
├── Dockerfile / docker-compose.yml    # 替代启动路径（node:22）
├── seed/                              # 旧表 DDL + 100 条虚构数据（3 条缺失可选字段）
├── workspace/                         # 初始 workspace：旧实现（server + client）
├── solution/                          # 参考解：迁移后 server + client + migrations
└── verifier/                          # 独立 verifier（functional/regression/migration/correctness）
```

## 快速开始

环境：Node.js **22+**（实测 Node v26.13.1，npm 11.20.0；`better-sqlite3@13.2.0`
的 `engines.node` 为 `>=22`，Node 18/20 请用 Docker 的 `node:22` 路径）、
Linux x86_64、无外部数据库 / 无登录 / 无密钥要求。

```bash
cd b5-migration
npm install
npm run seed          # 生成 data/legacy.db 与 data/solution.db（各 100 条虚构会籍）
npm run verify        # 验收入口：functional / regression / migration / correctness
```

本地起服务（端口与连接串一致：workspace 4101，solution 4102）：

```bash
# 旧实现（只读列表）：http://127.0.0.1:4101
PORT=4101 npm run start:workspace

# 参考解（启动时默认自动迁移；也可先显式 npm run migrate）：
# http://127.0.0.1:4102
npm run migrate
PORT=4102 npm run start:solution
```

手动执行迁移 / 回滚 / 状态：

```bash
node solution/migrations/run.js up     --db data/solution.db
node solution/migrations/run.js status --db data/solution.db
node solution/migrations/run.js down   --db data/solution.db
```

备选启动路径：

```bash
# nvm
nvm use 22 && npm run verify

# Docker（daemon 可用时）
docker compose run --rm verify
```

### 参数 / 配置载体（无硬编码魔法值）

| 参数 | 载体 | 默认值 | 怎么生效 | 回滚值 |
|---|---|---|---|---|
| workspace 端口 | 环境变量 `PORT` | `4101` | 启动进程时设置 | 删除变量即回 `4101` |
| solution 端口 | 环境变量 `PORT` | `4102` | 启动进程时设置 | 删除变量即回 `4102` |
| 旧库路径 | 环境变量 `B5_DB_PATH` | `data/legacy.db` | 启动/读取时解析 | 删除变量即回默认 |
| 新库路径 | 环境变量 `B5_DB_PATH` | `data/solution.db` | 启动/迁移时解析 | 删除变量即回默认 |
| 启动自动迁移 | 环境变量 `B5_AUTO_MIGRATE` | 未设置 = 开启 | `0` 关闭；启动时判断 | 删除变量/设为 `1` 恢复开启 |
| 迁移脚本目录 | `createSolutionApp({migrationsDir})` / `migrateUp(db, dir)` 参数 | `solution/migrations` | 调用时传入 | 不传即默认目录 |

## 验收入口与迁移判据

验收命令：`cd b5-migration && npm run verify`。
verifier 独立于 `solution/` 实现（自己的 SQL 执行器、独立投影查询与契约校验），
分四组断言：

- `functional`：旧/新 HTTP 契约、受控表单写入、迁移接口幂等、React 受控表单 SSR/交互结构、性能基线、交付物与许可证覆盖。
- `regression`：旧查询与种子快照 100 行一致；迁移前后投影一致率 100%；down→up 后业务数据不变；3 条缺失字段保持 `NULL`；旧接口在迁移后仍兼容。
- `migration`：空库（0 行）up 幂等；100 行回填 + `UNIQUE/CHECK/FK`；非法旧值/中途失败整体回滚；CLI up/down/status 往返；并发 3 个 `up` 串行化且不重复、`BEGIN IMMEDIATE` 写锁互斥。
- `correctness`：内置两个**不同**正确实现全部通过、4 个不完整/规避实现全部失败；一致率阈值恒为 `1.0`（99/100 必须失败）；不信任实现自报的 `compare()`，只查数据库。

迁移判据：

1. 迁移前后业务查询结果一致的行数比例 **100%**（100/100），字段逐项相等。
2. 缺失可选字段凭迁移前快照保留：`NULL` 必须保持 `NULL`，不补造新字段。
3. `up.sql` 幂等（空库与重复执行安全），`down.sql` 反向删表后旧查询 100% 恢复。
4. 同一 `member_id` 只能有一条 `membership_tier` / `membership_status` 记录（`UNIQUE(member_id)`）。
5. 迁移在 `BEGIN IMMEDIATE` 事务内完成，任一行失败整体回滚，不留半迁移状态。

## 验收标准逐条对应

| 验收标准 | 交付文件 | 验证测试 |
|---|---|---|
| 1. 完整题目四件套（任务说明 / 初始 workspace / 参考解 / verifier） | `README.md`、`workspace/`、`solution/`、`verifier/verify.js` | `verifier/checks/functional.js::functional_deliverable_layout_and_license_coverage` |
| 2. 环境独立启动并稳定复现 | `package.json`、`seed/`、`Dockerfile`、`docker-compose.yml` | `verifier/checks/migration.js::migration_cli_up_down_status_roundtrip`、`verifier/checks/functional.js::functional_performance_baseline` |
| 3. verifier 独立设计，覆盖功能/回归/正确性（含性能与交互） | `verifier/lib/common.js`、`verifier/lib/validator.js`、`verifier/checks/*.js` | `verifier/checks/functional.js::functional_client_controlled_form_ssr`、`verifier/checks/regression.js::regression_migrated_projection_matches_legacy_100_percent`、`verifier/checks/correctness.js::correctness_row_match_threshold_is_100_percent` |
| 4. 不完整实现与规避测试不通过；不同正确实现均通过 | `verifier/lib/implementations.js`、`verifier/lib/validator.js` | `verifier/checks/correctness.js::correctness_two_different_correct_implementations_pass`、`verifier/checks/correctness.js::correctness_incomplete_implementations_fail`、`verifier/checks/correctness.js::correctness_gaming_compare_report_is_not_trusted` |
| 5. 附来源与授权说明 | `LICENSE.sources.md` | `verifier/checks/functional.js::functional_deliverable_layout_and_license_coverage` |
