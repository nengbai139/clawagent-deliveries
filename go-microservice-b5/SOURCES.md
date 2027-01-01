# Sources and Licenses

本目录全部文件均为本单**自写代码 / 自写虚构数据**（除 `go.mod`/`go.sum` 声明的第三方依赖外），
采用 MIT License（见 `LICENSE.md`，允许 AI 训练、评测与改写）。
运行时仅使用 **Go 标准库**（`net/http`、`database/sql`、`embed`、`encoding/json`、`log/slog` 等）
与纯 Go SQLite 驱动 `modernc.org/sqlite v1.29.10`（BSD-3-Clause，经 `go.mod`/`go.sum` 锁定，未改其源码）。
所有订单与客户数据为虚构夹具，不含真实生产数据、个人隐私或有效凭证。

| 文件（相对 `go-microservice-b5/`） | 来源 | 许可 | 说明 |
|---|---|---|---|
| `README.md` | 自写 | MIT | 任务说明与 API/迁移契约 |
| `SOURCES.md` | 自写 | MIT | 本来源说明 |
| `LICENSE.md` | 自写 | MIT | MIT 许可 + AI 训练/改写授权 + 虚构数据声明 |
| `migrations/README.md` | 自写 | MIT | 规范迁移副本说明 |
| `migrations/0001_init.up.sql` | 自写 | MIT | 参考解建表 + UNIQUE 索引（规范副本） |
| `migrations/0001_init.down.sql` | 自写 | MIT | 参考解回滚脚本（规范副本） |
| `migrations/seed.sql` | 自写（虚构数据） | MIT | 5 条虚构种子订单（规范副本） |
| `workspace/go.mod` | 自写 | MIT | 初始工程模块定义，锁定 Go 1.22 与依赖 |
| `workspace/go.sum` | 自动生成（Go 工具链） | MIT | 依赖校验和 |
| `workspace/cmd/server/main.go` | 自写（Go 标准库） | MIT | HTTP 服务入口 |
| `workspace/cmd/migrate/main.go` | 自写（Go 标准库） | MIT | `up / down / seed` 迁移命令入口 |
| `workspace/cmd/inventory/main.go` | 自写（Go 标准库） | MIT | 库存服务入口（初始缺陷版：order 不调用它） |
| `workspace/internal/inventory/store.go` | 自写（Go 标准库） | MIT | 库存仓储（内存，并发安全） |
| `workspace/internal/inventory/handler.go` | 自写（Go 标准库） | MIT | 库存服务 HTTP 路由 |
| `workspace/internal/inventoryclient/client.go` | 自写（Go 标准库） | MIT | 库存服务 HTTP 客户端（初始缺陷版未接线） |
| `workspace/internal/config/config.go` | 自写（Go 标准库） | MIT | 环境变量配置读取 |
| `workspace/internal/store/db.go` | 自写（Go 标准库 + modernc sqlite 驱动） | MIT | SQLite 连接与 schema 检查 |
| `workspace/internal/store/order.go` | 自写（Go 标准库） | MIT | 领域模型、校验与错误定义 |
| `workspace/internal/store/repo.go` | 自写（Go 标准库） | MIT | `OrderRepo` 构造函数 |
| `workspace/internal/store/order_queries.go` | 自写（Go 标准库） | MIT | `GetOrder` 查询 |
| `workspace/internal/store/order_repo.go` | 自写（Go 标准库） | MIT | 初始缺陷实现（不完整事务/冲突处理） |
| `workspace/internal/httpapi/handler.go` | 自写（Go 标准库） | MIT | HTTP 路由与错误映射 |
| `workspace/internal/mock/mock_store.go` | 自写（Go 标准库） | MIT | 同构内存替身存储 |
| `workspace/internal/testdata/seed_orders.json` | 自写（虚构数据） | MIT | 5 条虚构订单夹具 |
| `workspace/migrations/embed.go` | 自写（Go 标准库 embed） | MIT | 内嵌 SQL 文件 |
| `workspace/migrations/0001_init.up.sql` | 自写 | MIT | 初始缺陷迁移（缺 UNIQUE 约束） |
| `workspace/migrations/0001_init.down.sql` | 自写 | MIT | 初始缺陷回滚（空操作） |
| `workspace/migrations/seed.sql` | 自写（虚构数据） | MIT | 5 条虚构种子订单 |
| `reference/go.mod` | 自写 | MIT | 参考解模块定义，锁定 Go 1.22 与依赖 |
| `reference/go.sum` | 自动生成（Go 工具链） | MIT | 依赖校验和 |
| `reference/cmd/server/main.go` | 自写（Go 标准库） | MIT | HTTP 服务入口 |
| `reference/cmd/migrate/main.go` | 自写（Go 标准库） | MIT | `up / down / seed` 迁移命令入口 |
| `reference/cmd/inventory/main.go` | 自写（Go 标准库） | MIT | 库存服务入口 |
| `reference/internal/inventory/store.go` | 自写（Go 标准库） | MIT | 库存仓储（内存，并发安全） |
| `reference/internal/inventory/handler.go` | 自写（Go 标准库） | MIT | 库存服务 HTTP 路由 |
| `reference/internal/inventoryclient/client.go` | 自写（Go 标准库） | MIT | 库存服务 HTTP 客户端（order 创建订单前预占库存） |
| `reference/internal/config/config.go` | 自写（Go 标准库） | MIT | 环境变量配置读取 |
| `reference/internal/config/config_test.go` | 自写（Go 标准库 testing） | MIT | 配置默认值/覆盖测试 |
| `reference/internal/store/db.go` | 自写（Go 标准库 + modernc sqlite 驱动） | MIT | SQLite 连接与 schema 检查 |
| `reference/internal/store/order.go` | 自写（Go 标准库） | MIT | 领域模型、校验与错误定义 |
| `reference/internal/store/repo.go` | 自写（Go 标准库） | MIT | `OrderRepo` 构造函数 |
| `reference/internal/store/order_queries.go` | 自写（Go 标准库） | MIT | `GetOrder` 查询 |
| `reference/internal/store/order_repo.go` | 自写（Go 标准库） | MIT | 参考解事务/并发安全实现 |
| `reference/internal/store/order_repo_test.go` | 自写（Go 标准库 testing） | MIT | 仓储单测（重复/并发/校验） |
| `reference/internal/httpapi/handler.go` | 自写（Go 标准库） | MIT | HTTP 路由与错误映射 |
| `reference/internal/httpapi/handler_test.go` | 自写（Go 标准库 testing） | MIT | HTTP 功能/回归/并发/性能测试 |
| `reference/internal/mock/mock_store.go` | 自写（Go 标准库） | MIT | 同构内存替身存储 |
| `reference/internal/testdata/seed_orders.json` | 自写（虚构数据） | MIT | 5 条虚构订单夹具 |
| `reference/migrations/embed.go` | 自写（Go 标准库 embed） | MIT | 内嵌 SQL 文件 |
| `reference/migrations/0001_init.up.sql` | 自写 | MIT | 参考解迁移（建表 + UNIQUE 索引） |
| `reference/migrations/0001_init.down.sql` | 自写 | MIT | 参考解迁移（完整删除表） |
| `reference/migrations/seed.sql` | 自写（虚构数据） | MIT | 5 条虚构种子订单 |
| `verifier/go.mod` | 自写 | MIT | 独立 verifier 模块定义 |
| `verifier/go.sum` | 自动生成（Go 工具链） | MIT | 依赖校验和 |
| `verifier/verify.sh` | 自写 | MIT | verifier 启动脚本 |
| `verifier/main.go` | 自写（Go 标准库） | MIT | verifier CLI 与汇总输出 |
| `verifier/verify.go` | 自写（Go 标准库 + modernc sqlite 驱动） | MIT | 8 条独立检查（含服务间通信）与 HTTP/DB 断言 |
| `verifier/acceptance_test.go` | 自写（Go 标准库 testing） | MIT | 验收标准测试（工件/启动/通过/拒绝/替代实现/来源） |

第三方依赖（非本仓库文件，经 Go module proxy 获取，未修改）：

- 模块：`modernc.org/sqlite v1.29.10`（内嵌 SQLite 3.45.3）及其传递依赖，见各 `go.mod` / `go.sum`；
  许可：BSD-3-Clause / 各依赖自身开源许可。
- Go 标准库：随 Go 1.22.12 工具链提供，BSD-3-Clause。
