# Harbor 任务：SaaS 多租户·数据管道重构（#08374 / 订单 17387）

## 背景与目标

一个面向 SaaS 的多租户计量数据管道需要从旧的「全局单租户脚本」重构为**租户维度隔离**的
可重复迁移 + 幂等回填管道。你要在空数据库上完成：

1. 执行 `db/migrations/001_up.sql` 建 5 张表：
   `tenants`、`plans`、`users`、`usage_events`、`billing_runs`；
2. 以 `fixtures/usage_events.json`（虚构种子，1200 条唯一事件 + 3 条重复事件）为输入，
   回填 `usage_events` 并生成每租户的 `billing_runs` 聚合；
3. 保证 `db/migrations/001_down.sql` 按外键依赖逆序删表，执行后回到空库。

## 数据口径

* **租户维度**：所有业务表通过 `tenant_id` 隔离；同一 `event_id` 在不同租户各自保留。
* **计量去重**：`usage_events` 有 `UNIQUE (tenant_id, event_id)`；重复事件计 0 次，
  先到先得（同一 key 后续出现的数量/金额忽略）。
* **金额精度**：金额列统一 `NUMERIC(20,4)`，四舍五入（HALF_UP）到 4 位小数；
  判分时金额差 > `0.0001` 判失败。
* **回填幂等**：迁移与回填重复执行不得产生重复行或改变聚合结果。
* **并发串行化**：同租户写入 `billing_runs` 前使用
  `SELECT id FROM tenants WHERE id = %s FOR UPDATE`。
* **空库验证**：迁移后 `\dt` 恰好 5 张表且 `billing_runs` 为 0 行；down 后 0 张表。

## 环境与启动（空库）

```bash
docker compose up -d                                   # PostgreSQL 14，宿主机端口 55432
export PIPELINE_DSN='postgresql://pipeline:pipeline@127.0.0.1:55432/pipeline_test'
export PIPELINE_BACKEND=postgres
python3 -m solution.migrate_and_backfill               # 参考解
python3 -m pytest -q --noconftest tests/test_pipeline.py tests/test_acceptance.py
```

无 PostgreSQL 时可设 `PIPELINE_BACKEND=mock`（`mock_pg.py` 内存替身）；
参数全部走 `PIPELINE_*` 环境变量，默认值与回滚值见 `docs/orders/17387.md`。

## 验收口径

1. 空库迁移成功：5 张表齐全、`billing_runs` 0 行；
2. 回填幂等：重复执行不产生重复行；
3. 租户隔离：租户间数据与账单互不影响；
4. 计量去重：`(tenant_id, event_id)` 重复计 0 次；
5. 金额精度：`NUMERIC(20,4)`，差 > `0.0001` 判失败；
6. down 后空库：`001_down.sql` 逆序删表；
7. 空提交（仅 `SELECT 1`）不得建表、判分必须失败。
