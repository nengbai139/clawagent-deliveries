# Rails 单体 · B5 功能开发题：会员访问轨迹（Member / VisitLog）

> 订单 18734。本题为脱敏的 **Rails 单体·功能开发** 任务：在既有 Rails 应用中补齐会员访问轨迹的模型、页面与写入接口。
> 所有数据均为虚构，由 `workspace/db/seeds.rb` 生成；不需要外部账号、数据库或网络。

## 1. 任务说明（给做题者）

会员空间平台需要管理“会员”及其“访问轨迹”。初始 workspace 已准备好 Rails 7.1 应用骨架、数据库迁移、种子数据与路由，但 **模型、控制器与页面尚未实现**。

请实现：

1. `app/models/member.rb`：`Member` 模型，`has_many :visit_logs`；`name`、`member_code` 必填，`member_code` 唯一（模型校验 + 数据库唯一索引）。
2. `app/models/visit_log.rb`：`VisitLog` 模型，`belongs_to :member`；`source`、`visited_at` 必填；(member_id, visited_at, source) 唯一。
3. `app/controllers/members_controller.rb`：
   - `GET /members/:id`：渲染会员详情页（HTML）或返回 JSON（`GET /members/:id.json`）；会员不存在返回 404；预加载轨迹避免 N+1。
   - `POST /members/:member_id/visit_logs`：写入一条访问轨迹，成功 201；会员不存在 404；校验失败 422；重复记录 409 或 422；写入时对会员行加锁防并发重复插入。
4. `app/views/members/show.html.erb`：渲染会员信息、访问轨迹列表与“今日最后一条访问”。

详细接口契约见 §4；参考解在 `solution/`（`cp -r solution/app/. workspace/app/` 即可套用）。

## 2. 交付物清单

| # | 交付物 | 路径 | 内容 |
|---|--------|------|------|
| 1 | 任务说明 | `README.md` | 场景、启动命令、接口契约、验收入口、迁移 up/down 与空库验证 |
| 2 | 初始 workspace | `workspace/` | Rails 7.1 应用骨架、`db/migrate/*_create_members.rb`、`*_create_visit_logs.rb`、`db/seeds.rb`、`config/routes.rb`、`db/schema.rb` |
| 3 | 参考解 | `solution/` | `app/models/member.rb`、`app/models/visit_log.rb`、`app/controllers/members_controller.rb`、`app/views/members/show.html.erb` |
| 4 | verifier | `spec/` | `spec/rails_helper.rb`、`spec/models/member_spec.rb`、`spec/requests/members_flow_spec.rb`、`spec/delivery_spec.rb` |
| 5 | 来源授权表 | `LICENSE.materials.md` | 列=文件名、来源、许可证、允许改写、允许训练 |
| 6 | 等价实现与自检脚本 | `alt_solution/`、`scripts/` | 验证“不同正确实现均通过、不完整/规避实现不通过” |

## 3. 环境与版本

| 组件 | 版本 |
|------|------|
| Ruby | 3.2.x（本次实测 3.2.3p157，Linux aarch64） |
| Rails | 7.1.x（`Gemfile.lock` 锁定 7.1.5.2） |
| 数据库 | SQLite3 3.x（`sqlite3` gem 1.7.3；本次实测 SQLite 3.45.2） |
| 测试 | RSpec 3.13 / rspec-rails 6.1.5 / Capybara 3.40.0 / FactoryBot 6.5.1 |

`workspace/Gemfile` 以 `~>` 锁定小版本区间（`rails ~> 7.1.5`、`sqlite3 ~> 1.7`、`rspec-rails ~> 6.1`、`capybara ~> 3.40`、`factory_bot_rails ~> 6.5`），`Gemfile.lock` 锁定精确版本。

## 4. 接口契约

### 4.1 路由

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/members/:id` | 会员详情 HTML 页面 |
| GET | `/members/:id.json` | 会员详情 JSON |
| POST | `/members/:member_id/visit_logs` | 写入访问轨迹（JSON） |

请求体（JSON 或表单）：
```json
{ "visit_log": { "source": "app", "visited_at": "2026-12-28T16:20:00Z" } }
```
`visited_at` 省略时默认当前时间（`Time.zone.now`）。

### 4.2 JSON 响应

`GET /members/:id.json`（200）：
```json
{
  "id": 1,
  "name": "张三（虚构）",
  "member_code": "M-0001",
  "visit_logs": [
    { "id": 3, "member_id": 1, "source": "app", "visited_at": "2026-12-28T18:30:00Z" }
  ],
  "latest_visit_today": { "id": 3, "member_id": 1, "source": "app", "visited_at": "2026-12-28T18:30:00Z" }
}
```
- `visit_logs` 按 `visited_at` 倒序（相同时间按 id 倒序）。
- `latest_visit_today` 为“当日（`Time.zone.today`，默认 UTC）最后一条记录”；当日没有记录时为 `null`；不返回昨天的记录。
- 会员不存在：HTML / JSON 均 404。

`POST /members/:member_id/visit_logs`：
- 201：`{ "id", "member_id", "source", "visited_at" }`（ISO8601 UTC）。
- 会员不存在：404；`source` 为空或 `visited_at` 非法：422；重复 `(member_id, visited_at, source)`：409 或 422（二者均视为通过）。

### 4.3 HTML 页面契约（供不同实现共同遵守）

- 页面可见会员 `name` 与 `member_code`。
- 必须存在元素 `#latest-visit-today`：其文本包含当日最后一条记录的 `source` 与 ISO8601 `visited_at`；当日无记录时文本包含“暂无”。
- 必须存在元素 `#visit-logs`：其文本包含全部轨迹的 `source` 与 ISO8601 `visited_at`。

### 4.4 数据与并发契约

- `members.member_code` 有唯一索引；`visit_logs` 有外键指向 `members`。
- `visit_logs(member_id, visited_at, source)` 有唯一索引。
- 写入轨迹时对会员行加锁（参考解 `member.with_lock`），并发提交同一 `(member_id, visited_at, source)` 时仅落库 1 条，另一次返回 409/422，不出现 500、不产生重复行。
- SQLite 默认事务为 `DEFERRED`，`workspace/config/initializers/sqlite_immediate_transactions.rb` 将 Rails 事务改为 `BEGIN IMMEDIATE`，使 SQLite 上的写事务串行化，等价实现“行锁”语义；该初始化器属于初始 workspace。
- 详情查询需预加载关联，避免 N+1：20 条轨迹时 GET JSON 的非事务 SQL 数 ≤ 4（`VERIFIER_QUERY_BUDGET` 可调）。

### 4.5 性能口径

- 3 轮 × 100 次 `GET /members/:id.json`（会员含 30 条轨迹），每轮取 P95（升序第 95 位），取三轮中位数；要求中位 P95 ≤ 300ms、错误率 = 0。

## 5. 快速开始

```bash
cd workspace
bundle install
bin/rails db:setup
bin/rails test:all
```

- `bin/setup` 等价于：`bundle check || bundle install` + `bin/rails db:prepare`。
- **初始 workspace**：尚未实现模型/控制器/页面，`bin/rails test:all` 会失败（可复现的初始态，见 `spec/` 断言）。
- **套用参考解**：

```bash
cp -r solution/app/. workspace/app/
cd workspace && bin/rails test:all
```

- **等价实现自检**（参考解通过、另一份实现通过、初始态失败、规避校验实现失败）：

```bash
BUNDLE_GEMFILE=workspace/Gemfile bundle exec ruby scripts/verify_delivery.rb
```

## 6. 数据库迁移 up/down 与空库验证

迁移文件：`workspace/db/migrate/20260101000001_create_members.rb`、`workspace/db/migrate/20260101000002_create_visit_logs.rb`，均显式实现 `up` / `down`。

```bash
bash scripts/verify_migrations.sh
```

脚本在临时空 SQLite 文件上依次执行：`db:create → db:migrate`（记录 schema 版本与表）→ `db:rollback STEP=2`（验证 `down` 后业务表消失）→ `db:migrate` + `db:seed` → 再次 `db:seed`（验证幂等）。

完整 `db:setup` 验证（空库）：

```bash
cd workspace
rm -f storage/development.sqlite3 storage/test.sqlite3
bin/rails db:setup
```

## 7. 配置参数与载体（无硬编码说明）

所有可调参数均通过环境变量读取，改值后下次命令立即生效（进程级，无需改代码；Rails 进程需重启）：

| 变量 | 默认/回滚值 | 读取位置 | 作用 |
|------|-------------|----------|------|
| `APP_TIME_ZONE` | `UTC` | `workspace/config/application.rb` | 应用时区（“当日”边界） |
| `RAILS_MAX_THREADS` | `5` | `workspace/config/database.yml` | SQLite 连接池 |
| `APP_DATABASE_PATH` | `storage/development.sqlite3` | `workspace/config/database.yml` | 开发/生产 DB 路径 |
| `APP_TEST_DATABASE_PATH` | `storage/test.sqlite3` | `workspace/config/database.yml` | 测试 DB 路径 |
| `SECRET_KEY_BASE` | 本地测试兜底串（生产强制必配） | `workspace/config/application.rb`、`config/environments/production.rb` | Rails 密钥 |
| `VERIFIER_P95_LIMIT_MS` | `300` | `spec/rails_helper.rb::VerifierConfig` | P95 性能阈值（ms） |
| `VERIFIER_PERF_SAMPLES` | `100` | `spec/rails_helper.rb::VerifierConfig` | 每轮采样次数 |
| `VERIFIER_PERF_ROUNDS` | `3` | `spec/rails_helper.rb::VerifierConfig` | 性能轮数（取中位数） |
| `VERIFIER_QUERY_BUDGET` | `4` | `spec/rails_helper.rb::VerifierConfig` | N+1 查询数上限 |

示例：临时放宽阈值 `VERIFIER_P95_LIMIT_MS=500 bin/rails test:all`；回滚值即默认值 `300`。

## 8. 验收标准逐条对应

| 验收标准 | 对应交付物 | 对应测试 |
|----------|------------|----------|
| 1. 完整 Rails 单体功能开发题：任务说明、初始 workspace、参考解、verifier 齐全 | `README.md`、`workspace/`、`solution/`、`spec/` | `delivery_spec::test_deliverable_layout_is_complete`、`delivery_spec::test_readme_documents_setup_and_acceptance_mapping` |
| 2. 环境能独立启动并稳定复现 | `workspace/Gemfile(.lock)`、`db/migrate/*`、`db/seeds.rb`、`scripts/verify_migrations.sh` | `member_spec::test_schema_matches_migration_contract`、`delivery_spec::test_migrations_define_up_and_down` |
| 3. verifier 独立设计，覆盖功能/回归/正确性/性能/交互 | `spec/models/member_spec.rb`、`spec/requests/members_flow_spec.rb` | `member_spec::test_db_enforces_unique_member_code`、`members_flow_spec::test_show_json_returns_member_and_visit_logs_ordered_desc`、`members_flow_spec::test_show_html_renders_member_and_latest_visit_today`、`members_flow_spec::test_show_does_not_n_plus_one_queries`、`members_flow_spec::test_show_json_performance_p95_and_error_rate`、`members_flow_spec::test_concurrent_duplicate_visit_log_creates_only_one_row` |
| 4. 不完整实现与规避测试不通过；不同正确实现均通过 | `solution/` 与 `alt_solution/`、`scripts/verify_delivery.rb` | `VerifierSelfCheck::test_reference_solution_passes`、`VerifierSelfCheck::test_alternative_solution_passes`、`VerifierSelfCheck::test_pristine_workspace_fails`、`VerifierSelfCheck::test_cheating_solution_fails` |
| 5. 附来源与授权说明 | `LICENSE.materials.md`、`workspace/db/seeds.rb`（全部虚构） | `delivery_spec::test_seeds_are_fictional_and_deterministic`、`delivery_spec::test_license_materials_table_covers_deliverable_files`、`delivery_spec::test_no_real_credentials_are_committed` |
