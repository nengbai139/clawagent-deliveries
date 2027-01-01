# migrations/

这里的 `0001_init.up.sql` / `0001_init.down.sql` / `seed.sql` 是**参考解**迁移脚本的
规范副本，与 `reference/migrations/` 内容一致。

- `workspace/migrations/` 是初始工程的有缺陷版本（缺 `UNIQUE` 约束、down 为空操作）；
- `reference/migrations/` 是修复后的版本（`UNIQUE INDEX` + 完整 drop）；
- 每个工程通过 `migrations/embed.go` 内嵌 SQL，由 `cmd/migrate up|down|seed` 执行
  （数据源：环境变量 `ORDERS_DB_PATH`）。
