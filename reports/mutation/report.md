# 变异测试报告

- 生成时间（UTC）：2026-12-23T22:29:11Z
- 命令：`.venv/bin/python scripts/mutation_check.py | tee reports/mutation/mutation.log`
- 环境：Python 3.12.3 / Linux-6.8.0-124-generic-aarch64-with-glibc2.39
- 被测代码：`reference/solution/`（5 个文件）
- 判分测试集：`task/tests/test_query_path.py`、`task/tests/test_cache_layer.py`、`task/tests/test_api.py`、`task/tests/test_perf.py`、`task/tests/test_config.py`（`-x` 快速失败）
- 变异总数：22；检出（killed）：22/22；未检出（survived）：0
- **变异得分：100.0%**（阈值 ≥ 70%）

## 按变异算子汇总

| 变异算子 | 检出 | 未检出 | 得分 |
|---|---:|---:|---:|
| LRU 淘汰方向反转 | 1 | 0 | 100.0% |
| 常量替换 | 1 | 0 | 100.0% |
| 异常分支替换 | 1 | 0 | 100.0% |
| 排序方向反转 | 1 | 0 | 100.0% |
| 条件分支替换 | 1 | 0 | 100.0% |
| 步长边界替换 | 1 | 0 | 100.0% |
| 比较运算符替换 | 2 | 0 | 100.0% |
| 漏项列表清空 | 1 | 0 | 100.0% |
| 状态码替换 | 1 | 0 | 100.0% |
| 算术运算符替换 | 2 | 0 | 100.0% |
| 缓存键冲突 | 1 | 0 | 100.0% |
| 语句删除 | 5 | 0 | 100.0% |
| 边界加一 | 1 | 0 | 100.0% |
| 过期时间替换 | 1 | 0 | 100.0% |
| 返回值替换 | 1 | 0 | 100.0% |
| 键名偏移替换 | 1 | 0 | 100.0% |

## 逐条变异明细

| 编号 | 变异算子 | 注入点 | 检出 | 未检出 | 得分 | 说明 | 触发测试 |
|---|---|---|---:|---:|---:|---|---|
| M01 | 算术运算符替换 | `reference/solution/query_path.py:106` | yes | no | 100% | 写入观测时不递增 obs_count | `FAILED task/tests/test_query_path.py::test_record_observation_updates_summary_and_last_ts` |
| M02 | 条件分支替换 | `reference/solution/query_path.py:108` | yes | no | 100% | last_obs_ts 永不前移 | `FAILED task/tests/test_query_path.py::test_record_observation_updates_summary_and_last_ts` |
| M03 | 排序方向反转 | `reference/solution/query_path.py:67` | yes | no | 100% | 最近观测返回最旧而非最新 | `FAILED task/tests/test_query_path.py::test_detail_returns_bounded_sorted_recent_observations` |
| M04 | 算术运算符替换 | `reference/solution/query_path.py:135` | yes | no | 100% | 全量重算摘要多算 1 条 | `FAILED task/tests/test_query_path.py::test_refresh_all_summaries_repairs_drifted_columns` |
| M05 | 步长边界替换 | `reference/solution/query_path.py:45` | yes | no | 100% | 分块步长偏大导致分块数/参数上界错误 | `FAILED task/tests/test_query_path.py::test_batch_summaries_chunking_bounds_parameters` |
| M06 | 常量替换 | `reference/solution/query_path.py:36` | yes | no | 100% | 默认批量分块退化为逐条查询(N+1) | `FAILED task/tests/test_query_path.py::test_batch_summaries_single_query_and_missing_ids` |
| M07 | 边界加一 | `reference/solution/query_path.py:69` | yes | no | 100% | 最近观测条数越界 | `FAILED task/tests/test_query_path.py::test_detail_returns_bounded_sorted_recent_observations` |
| M08 | 返回值替换 | `reference/solution/query_path.py:112` | yes | no | 100% | record_observation 不返回更新后的摘要 | `FAILED task/tests/test_query_path.py::test_record_observation_updates_summary_and_last_ts` |
| M09 | 比较运算符替换 | `reference/solution/cache_layer.py:45` | yes | no | 100% | TTL 恰好到期时仍命中 | `FAILED task/tests/test_cache_layer.py::test_cache_hit_miss_and_exact_ttl_boundary` |
| M10 | 语句删除 | `reference/solution/cache_layer.py:50` | yes | no | 100% | 命中计数不自增 | `FAILED task/tests/test_cache_layer.py::test_cache_hit_miss_and_exact_ttl_boundary` |
| M11 | 过期时间替换 | `reference/solution/cache_layer.py:56` | yes | no | 100% | 写入即过期 | `FAILED task/tests/test_cache_layer.py::test_cache_hit_miss_and_exact_ttl_boundary` |
| M12 | LRU 淘汰方向反转 | `reference/solution/cache_layer.py:59` | yes | no | 100% | 淘汰最新项而非最久未用项 | `FAILED task/tests/test_cache_layer.py::test_cache_lru_eviction_bounds_capacity` |
| M13 | 比较运算符替换 | `reference/solution/cache_layer.py:54` | yes | no | 100% | TTL=0 时关闭缓存配置失效 | `FAILED task/tests/test_cache_layer.py::test_cache_ttl_zero_disables_caching` |
| M14 | 语句删除 | `reference/solution/cache_layer.py:63` | yes | no | 100% | invalidate 不删除缓存项 | `FAILED task/tests/test_cache_layer.py::test_cache_invalidate_and_clear - Asse...` |
| M15 | 语句删除 | `reference/solution/cache_layer.py:49` | yes | no | 100% | 命中时不刷新 LRU 顺序 | `FAILED task/tests/test_cache_layer.py::test_cache_lru_eviction_bounds_capacity` |
| M16 | 语句删除 | `reference/solution/api.py:69` | yes | no | 100% | 摘要查询不回填缓存 | `FAILED task/tests/test_api.py::test_summary_cache_hit_avoids_db_and_write_invalidates` |
| M17 | 语句删除 | `reference/solution/api.py:116` | yes | no | 100% | 写入后不失效摘要缓存 | `FAILED task/tests/test_api.py::test_post_observation_201_and_summary_updated` |
| M18 | 异常分支替换 | `reference/solution/api.py:68` | yes | no | 100% | 未知患者返回 200 而非 404 | `FAILED task/tests/test_api.py::test_health_and_unknown_patient_404 - fastapi....` |
| M19 | 状态码替换 | `reference/solution/api.py:119` | yes | no | 100% | 创建观测返回 200 而非 201 | `FAILED task/tests/test_api.py::test_post_observation_201_and_summary_updated` |
| M20 | 键名偏移替换 | `reference/solution/api.py:94` | yes | no | 100% | 批量结果 id 键偏移 | `FAILED task/tests/test_api.py::test_batch_endpoint_returns_items_and_missing` |
| M21 | 漏项列表清空 | `reference/solution/api.py:95` | yes | no | 100% | 不返回缺失 patient_id | `FAILED task/tests/test_api.py::test_batch_endpoint_returns_items_and_missing` |
| M22 | 缓存键冲突 | `reference/solution/api.py:53` | yes | no | 100% | 详情端点复用摘要缓存键 | `FAILED task/tests/test_api.py::test_summary_and_detail_cache_keys_do_not_collide` |
