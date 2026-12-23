# 基线模型试做记录

- 时间（UTC）：2026-12-23T22:28:29Z
- 试做方式：仅依据 `task/instruction.md` / `task/README.md` 的接口与数据契约编写 naive 实现
  （`reports/audit/baseline_attempt/baseline_solution/`）：实时聚合、逐条查询、
  无缓存回填/失效、无批量 IN；未使用 `reference/solution/` 的优化实现。
  注：当前运行环境无外部 LLM API，本记录以确定性 naive 基线求解器作为模型试做代理，
  其源码可复核并可按下方命令重跑。
- 复现命令：`PYTHONPATH=.:reports/audit/baseline_attempt EMR_SOLUTION_MODULE=baseline_solution .venv/bin/python -m pytest task/tests -q -rA --ignore=task/tests/test_empty_submission.py`
- 退出码：1
- 结果摘要：11 failed, 32 passed in 6.67s
- 成功用例（32 条）：功能正确性（迁移、摘要/详情/写入接口、独立 oracle 对照）可通过
- 失败用例（11 条）：性能/容量/缓存工程缺口

## 成功路径用例

- `task/tests/test_api.py::test_batch_endpoint_empty_payload`
- `task/tests/test_api.py::test_batch_endpoint_returns_items_and_missing`
- `task/tests/test_api.py::test_detail_endpoint_bounded_recent`
- `task/tests/test_api.py::test_health_and_unknown_patient_404`
- `task/tests/test_api.py::test_post_observation_201_and_summary_updated`
- `task/tests/test_api.py::test_post_observation_unknown_encounter_400`
- `task/tests/test_api.py::test_post_observation_unknown_patient_404`
- `task/tests/test_api.py::test_summary_and_detail_cache_keys_do_not_collide`
- `task/tests/test_api.py::test_summary_endpoint_matches_database`
- `task/tests/test_cache_layer.py::test_cache_ttl_zero_disables_caching`
- `task/tests/test_config.py::test_env_overrides_and_rollback_restores_defaults`
- `task/tests/test_config.py::test_no_hardcoded_config_values_in_solution`
- `task/tests/test_deliverables.py::test_acceptance_criteria_mapping_table_complete`
- `task/tests/test_deliverables.py::test_audit_and_baseline_records_complete`
- `task/tests/test_deliverables.py::test_harbor_manifest_environment_and_port_consistency`
- `task/tests/test_deliverables.py::test_licenses_and_upstream_provenance`
- `task/tests/test_deliverables.py::test_milestones_graph_and_checkpoints_present`
- `task/tests/test_deliverables.py::test_mutation_report_meets_threshold_and_columns`
- `task/tests/test_migration.py::test_down_removes_all_tables_and_reup_succeeds`
- `task/tests/test_migration.py::test_fresh_database_up_records_versions_and_schema`
- `task/tests/test_migration.py::test_migration_verify_roundtrip_on_empty_database`
- `task/tests/test_migration.py::test_seed_down_clears_rows_without_dropping_schema`
- `task/tests/test_migration.py::test_seed_is_deterministic_and_fictional`
- `task/tests/test_perf.py::test_detail_p95_and_two_query_budget`
- `task/tests/test_perf.py::test_summary_p95_latency_and_error_rate`
- `task/tests/test_query_path.py::test_batch_summaries_empty_input_is_zero_queries`
- `task/tests/test_query_path.py::test_detail_returns_bounded_sorted_recent_observations`
- `task/tests/test_query_path.py::test_record_observation_unknown_patient_raises`
- `task/tests/test_query_path.py::test_record_observation_updates_summary_and_last_ts`
- `task/tests/test_query_path.py::test_refresh_single_patient_summary`
- `task/tests/test_query_path.py::test_summary_matches_observation_oracle`
- `task/tests/test_query_path.py::test_unknown_patient_summary_returns_none`

## 失败路径用例（说明难度来自工程内部依赖）

- `task/tests/test_api.py::test_summary_cache_hit_avoids_db_and_write_invalidates`
- `task/tests/test_cache_layer.py::test_cache_expires_after_ttl_not_before`
- `task/tests/test_cache_layer.py::test_cache_hit_miss_and_exact_ttl_boundary`
- `task/tests/test_cache_layer.py::test_cache_invalidate_and_clear`
- `task/tests/test_cache_layer.py::test_cache_is_configured_from_settings`
- `task/tests/test_cache_layer.py::test_cache_lru_eviction_bounds_capacity`
- `task/tests/test_perf.py::test_batch_capacity_chunk_bound_at_scale`
- `task/tests/test_perf.py::test_batch_summaries_p95_and_query_budget`
- `task/tests/test_query_path.py::test_batch_summaries_chunking_bounds_parameters`
- `task/tests/test_query_path.py::test_batch_summaries_single_query_and_missing_ids`
- `task/tests/test_query_path.py::test_refresh_all_summaries_repairs_drifted_columns`

## 完整输出（真实运行，路径已替换为仓库相对路径/临时占位）

```text
.........FFFF.FF..............F.F..F.FF....                              [100%]
=================================== FAILURES ===================================
____________ test_summary_cache_hit_avoids_db_and_write_invalidates ____________

db_engine = Engine(sqlite+pysqlite:///<tmp>/test_summary_cache_hit_avoids_0/emr_test.db)
solution = namespace(name='baseline_solution', package=<module 'baseline_solution' from '<repo>' from 'reports/audit/baseline_attempt/baseline_solution/api.py'>)
settings = Settings(database_url='sqlite+pysqlite:///./emr_local.db', host='127.0.0.1', port=8000, cache_ttl_seconds=30.0, cache_...perf_warmup_rounds=2, perf_p95_budget_ms=250.0, perf_error_budget=0.0, perf_patients_per_round=20, perf_batch_size=120)
counter = <task.tests.conftest.StatementCounter object at 0xfe7f832242f0>

    def test_summary_cache_hit_avoids_db_and_write_invalidates(db_engine, solution, settings, counter):
        client = make_client(db_engine, solution, settings_obj=settings)
        counter.reset()
        first = client.get("/api/v1/patients/4/summary")
        assert first.status_code == 200
        first_queries = counter.count
        assert first_queries >= 1
    
        counter.reset()
        second = client.get("/api/v1/patients/4/summary")
        assert second.status_code == 200
        assert second.json() == first.json()
>       assert counter.count == 0  # 命中缓存，0 条 SQL
E       assert 1 == 0
E        +  where 1 = <task.tests.conftest.StatementCounter object at 0xfe7f832242f0>.count

task/tests/test_api.py:142: AssertionError
____________________ test_cache_is_configured_from_settings ____________________

solution = namespace(name='baseline_solution', package=<module 'baseline_solution' from '<repo>' from 'reports/audit/baseline_attempt/baseline_solution/api.py'>)
settings = Settings(database_url='sqlite+pysqlite:///./emr_local.db', host='127.0.0.1', port=8000, cache_ttl_seconds=30.0, cache_...perf_warmup_rounds=2, perf_p95_budget_ms=250.0, perf_error_budget=0.0, perf_patients_per_round=20, perf_batch_size=120)

    def test_cache_is_configured_from_settings(solution, settings):
        cache = solution.cache_layer.TTLCache()
>       assert cache.ttl_seconds == settings.cache_ttl_seconds
E       AssertionError: assert None == 30.0
E        +  where None = <baseline_solution.cache_layer.TTLCache object at 0xfe7f84615070>.ttl_seconds
E        +  and   30.0 = Settings(database_url='sqlite+pysqlite:///./emr_local.db', host='127.0.0.1', port=8000, cache_ttl_seconds=30.0, cache_...perf_warmup_rounds=2, perf_p95_budget_ms=250.0, perf_error_budget=0.0, perf_patients_per_round=20, perf_batch_size=120).cache_ttl_seconds

task/tests/test_cache_layer.py:19: AssertionError
__________________ test_cache_hit_miss_and_exact_ttl_boundary __________________

solution = namespace(name='baseline_solution', package=<module 'baseline_solution' from '<repo>' from 'reports/audit/baseline_attempt/baseline_solution/api.py'>)
settings = Settings(database_url='sqlite+pysqlite:///./emr_local.db', host='127.0.0.1', port=8000, cache_ttl_seconds=30.0, cache_...perf_warmup_rounds=2, perf_p95_budget_ms=250.0, perf_error_budget=0.0, perf_patients_per_round=20, perf_batch_size=120)

    def test_cache_hit_miss_and_exact_ttl_boundary(solution, settings):
        cache_mod = solution.cache_layer
        clock = FakeClock()
        cache = cache_mod.TTLCache(
            ttl_seconds=settings.cache_ttl_seconds,
            max_entries=settings.cache_max_entries,
            clock=clock,
        )
        cache.set("patient:1", {"id": 1})
>       assert cache.get("patient:1") == {"id": 1}
E       AssertionError: assert <object object at 0xfe7f848f0ed0> == {'id': 1}
E        +  where <object object at 0xfe7f848f0ed0> = get('patient:1')
E        +    where get = <baseline_solution.cache_layer.TTLCache object at 0xfe7f84616b40>.get

task/tests/test_cache_layer.py:32: AssertionError
___________________ test_cache_expires_after_ttl_not_before ____________________

solution = namespace(name='baseline_solution', package=<module 'baseline_solution' from '<repo>' from 'reports/audit/baseline_attempt/baseline_solution/api.py'>)
settings = Settings(database_url='sqlite+pysqlite:///./emr_local.db', host='127.0.0.1', port=8000, cache_ttl_seconds=30.0, cache_...perf_warmup_rounds=2, perf_p95_budget_ms=250.0, perf_error_budget=0.0, perf_patients_per_round=20, perf_batch_size=120)

    def test_cache_expires_after_ttl_not_before(solution, settings):
        clock = FakeClock()
        cache = solution.cache_layer.TTLCache(
            ttl_seconds=settings.cache_ttl_seconds,
            max_entries=settings.cache_max_entries,
            clock=clock,
        )
        cache.set("k", "v")
        clock.advance(settings.cache_ttl_seconds - 0.001)
>       assert cache.get("k") == "v"
E       AssertionError: assert <object object at 0xfe7f848f0ed0> == 'v'
E        +  where <object object at 0xfe7f848f0ed0> = get('k')
E        +    where get = <baseline_solution.cache_layer.TTLCache object at 0xfe7f846141d0>.get

task/tests/test_cache_layer.py:51: AssertionError
___________________ test_cache_lru_eviction_bounds_capacity ____________________

solution = namespace(name='baseline_solution', package=<module 'baseline_solution' from '<repo>' from 'reports/audit/baseline_attempt/baseline_solution/api.py'>)

    def test_cache_lru_eviction_bounds_capacity(solution):
        cache = solution.cache_layer.TTLCache(ttl_seconds=30, max_entries=3)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
>       assert cache.get("a") == 1  # refresh a
E       AssertionError: assert <object object at 0xfe7f848f0ed0> == 1
E        +  where <object object at 0xfe7f848f0ed0> = get('a')
E        +    where get = <baseline_solution.cache_layer.TTLCache object at 0xfe7f845f2b70>.get

task/tests/test_cache_layer.py:69: AssertionError
_______________________ test_cache_invalidate_and_clear ________________________

solution = namespace(name='baseline_solution', package=<module 'baseline_solution' from '<repo>' from 'reports/audit/baseline_attempt/baseline_solution/api.py'>)

    def test_cache_invalidate_and_clear(solution):
        cache = solution.cache_layer.TTLCache(ttl_seconds=30, max_entries=8)
        cache.set("k1", 1)
        cache.set("k2", 2)
        cache.invalidate("k1")
        assert cache.get("k1") is solution.cache_layer.CACHE_MISS
>       assert cache.get("k2") == 2
E       AssertionError: assert <object object at 0xfe7f848f0ed0> == 2
E        +  where <object object at 0xfe7f848f0ed0> = get('k2')
E        +    where get = <baseline_solution.cache_layer.TTLCache object at 0xfe7f845f0290>.get

task/tests/test_cache_layer.py:85: AssertionError
__________________ test_batch_summaries_p95_and_query_budget ___________________

perf_engine = Engine(sqlite+pysqlite:///<tmp>/perf0/perf.db)
solution = namespace(name='baseline_solution', package=<module 'baseline_solution' from '<repo>' from 'reports/audit/baseline_attempt/baseline_solution/api.py'>)
settings = Settings(database_url='sqlite+pysqlite:///./emr_local.db', host='127.0.0.1', port=8000, cache_ttl_seconds=30.0, cache_...perf_warmup_rounds=2, perf_p95_budget_ms=250.0, perf_error_budget=0.0, perf_patients_per_round=20, perf_batch_size=120)

    def test_batch_summaries_p95_and_query_budget(perf_engine, solution, settings):
        client = make_client(perf_engine, solution, settings_obj=settings)
        counter = StatementCounter(perf_engine)
        ids = list(range(1, settings.perf_batch_size + 1))
        expected_chunks = expected_chunk_count(len(ids), settings.batch_chunk_size)
        round_p95: list[float] = []
        errors = 0
        total = 0
        max_queries = 0
        try:
            for _ in range(settings.perf_rounds):
                latencies: list[float] = []
                for _i in range(settings.perf_patients_per_round):
                    counter.reset()
                    t0 = time.perf_counter()
                    resp = client.post("/api/v1/patients/summaries", json={"patient_ids": ids})
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    total += 1
                    if resp.status_code != 200:
                        errors += 1
                    else:
                        body = resp.json()
                        assert len(body["items"]) == settings.perf_batch_size
                        assert body["missing_ids"] == []
                        max_queries = max(max_queries, counter.count)
                    latencies.append(elapsed_ms)
                round_p95.append(_p95(latencies))
        finally:
            counter.close()
    
        median_p95, kept = _summarize(round_p95, settings)
        error_rate = errors / total
        print(
            "PERF_BATCH "
            + json.dumps(
                {
                    "endpoint": "POST /api/v1/patients/summaries",
                    "batch_size": settings.perf_batch_size,
                    "chunk_size": settings.batch_chunk_size,
                    "expected_chunks": expected_chunks,
                    "rounds": settings.perf_rounds,
                    "kept_rounds": len(kept),
                    "median_p95_ms": round(median_p95, 4),
                    "error_rate": error_rate,
                    "total_requests": total,
                    "max_db_queries_per_request": max_queries,
                },
                sort_keys=True,
            )
        )
        assert error_rate <= settings.perf_error_budget
        assert median_p95 <= settings.perf_p95_budget_ms
>       assert max_queries <= expected_chunks  # 分块批量 IN，禁止 N+1
E       assert 120 <= 1

task/tests/test_perf.py:137: AssertionError
----------------------------- Captured stdout call -----------------------------
PERF_BATCH {"batch_size": 120, "chunk_size": 500, "endpoint": "POST /api/v1/patients/summaries", "error_rate": 0.0, "expected_chunks": 1, "kept_rounds": 9, "max_db_queries_per_request": 120, "median_p95_ms": 15.6971, "rounds": 11, "total_requests": 220}
___________________ test_batch_capacity_chunk_bound_at_scale ___________________

perf_engine = Engine(sqlite+pysqlite:///<tmp>/perf0/perf.db)
solution = namespace(name='baseline_solution', package=<module 'baseline_solution' from '<repo>' from 'reports/audit/baseline_attempt/baseline_solution/api.py'>)
settings = Settings(database_url='sqlite+pysqlite:///./emr_local.db', host='127.0.0.1', port=8000, cache_ttl_seconds=30.0, cache_...perf_warmup_rounds=2, perf_p95_budget_ms=250.0, perf_error_budget=0.0, perf_patients_per_round=20, perf_batch_size=120)

    def test_batch_capacity_chunk_bound_at_scale(perf_engine, solution, settings):
        client = make_client(perf_engine, solution, settings_obj=settings)
        counter = StatementCounter(perf_engine)
        ids = list(range(1, 1201))  # 1200 个 id，其中 150 个存在
        expected_chunks = expected_chunk_count(len(ids), settings.batch_chunk_size)
        try:
            counter.reset()
            resp = client.post("/api/v1/patients/summaries", json={"patient_ids": ids})
            statements = counter.count
            param_counts = list(counter.parameter_counts)
        finally:
            counter.close()
        assert resp.status_code == 200
        body = resp.json()
        assert len(body["items"]) == PERF_PATIENTS
        assert len(body["missing_ids"]) == 1200 - PERF_PATIENTS
>       assert statements == expected_chunks
E       assert 1200 == 3

task/tests/test_perf.py:207: AssertionError
______________ test_refresh_all_summaries_repairs_drifted_columns ______________

db_engine = Engine(sqlite+pysqlite:///<tmp>/test_refresh_all_summaries_rep0/emr_test.db)
solution = namespace(name='baseline_solution', package=<module 'baseline_solution' from '<repo>' from 'reports/audit/baseline_attempt/baseline_solution/api.py'>)

    def test_refresh_all_summaries_repairs_drifted_columns(db_engine, solution):
        qp = solution.query_path
        with db_engine.begin() as conn:
            conn.execute(text("UPDATE patients SET obs_count = 0, last_obs_ts = NULL"))
        with db_engine.connect() as conn:
>           assert qp.get_patient_summary(conn, 1)["obs_count"] == 0
E           assert 100 == 0

task/tests/test_query_path.py:36: AssertionError
______________ test_batch_summaries_single_query_and_missing_ids _______________

db_engine = Engine(sqlite+pysqlite:///<tmp>/test_batch_summaries_single_qu0/emr_test.db)
solution = namespace(name='baseline_solution', package=<module 'baseline_solution' from '<repo>' from 'reports/audit/baseline_attempt/baseline_solution/api.py'>)
counter = <task.tests.conftest.StatementCounter object at 0xfe7f83301790>

    def test_batch_summaries_single_query_and_missing_ids(db_engine, solution, counter):
        qp = solution.query_path
        requested = list(range(1, 31)) + [999999, 1]
        counter.reset()
        with db_engine.connect() as conn:
            result = qp.get_patient_summaries(conn, requested)
        assert set(result) == set(range(1, 31))
        assert 999999 not in result
>       assert counter.count == 1
E       assert 31 == 1
E        +  where 31 = <task.tests.conftest.StatementCounter object at 0xfe7f83301790>.count

task/tests/test_query_path.py:71: AssertionError
_______________ test_batch_summaries_chunking_bounds_parameters ________________

db_engine = Engine(sqlite+pysqlite:///<tmp>/test_batch_summaries_chunking_0/emr_test.db)
solution = namespace(name='baseline_solution', package=<module 'baseline_solution' from '<repo>' from 'reports/audit/baseline_attempt/baseline_solution/api.py'>)
counter = <task.tests.conftest.StatementCounter object at 0xfe7f82efb860>

    def test_batch_summaries_chunking_bounds_parameters(db_engine, solution, counter):
        qp = solution.query_path
        chunk_size = 4
        requested = list(range(1, 31))
        counter.reset()
        with db_engine.connect() as conn:
            result = qp.get_patient_summaries(conn, requested, chunk_size=chunk_size)
        assert len(result) == 30
>       assert counter.count == math.ceil(len(requested) / chunk_size)
E       assert 30 == 8
E        +  where 30 = <task.tests.conftest.StatementCounter object at 0xfe7f82efb860>.count
E        +  and   8 = <built-in function ceil>((30 / 4))
E        +    where <built-in function ceil> = math.ceil
E        +    and   30 = len([1, 2, 3, 4, 5, 6, ...])

task/tests/test_query_path.py:82: AssertionError
==================================== PASSES ====================================
______________ test_migration_verify_roundtrip_on_empty_database _______________
----------------------------- Captured stdout call -----------------------------
applied 0001 (001_init.sql, 7 statements)
applied 0002 (002_seed.sql, 67 statements)
reverted 0002 (002_seed_down.sql, 3 statements)
reverted 0001 (001_init_down.sql, 3 statements)
applied 0001 (001_init.sql, 7 statements)
___________________ test_summary_p95_latency_and_error_rate ____________________
----------------------------- Captured stdout call -----------------------------
PERF_SUMMARY {"endpoint": "GET /api/v1/patients/{id}/summary", "error_rate": 0.0, "kept_rounds": 9, "max_db_queries_per_request": 1, "median_p95_ms": 2.5027, "p50_ms": 2.3483, "p99_ms": 3.4463, "rounds": 11, "total_requests": 220, "warmup_rounds": 2}
_____________________ test_detail_p95_and_two_query_budget _____________________
----------------------------- Captured stdout call -----------------------------
PERF_DETAIL {"endpoint": "GET /api/v1/patients/{id}/detail", "error_rate": 0.0, "kept_rounds": 9, "max_db_queries_per_request": 2, "median_p95_ms": 2.8065, "rounds": 11, "total_requests": 220}
=========================== short test summary info ============================
PASSED task/tests/test_api.py::test_health_and_unknown_patient_404
PASSED task/tests/test_api.py::test_summary_endpoint_matches_database
PASSED task/tests/test_api.py::test_batch_endpoint_returns_items_and_missing
PASSED task/tests/test_api.py::test_batch_endpoint_empty_payload
PASSED task/tests/test_api.py::test_post_observation_201_and_summary_updated
PASSED task/tests/test_api.py::test_post_observation_unknown_patient_404
PASSED task/tests/test_api.py::test_post_observation_unknown_encounter_400
PASSED task/tests/test_api.py::test_detail_endpoint_bounded_recent
PASSED task/tests/test_api.py::test_summary_and_detail_cache_keys_do_not_collide
PASSED task/tests/test_cache_layer.py::test_cache_ttl_zero_disables_caching
PASSED task/tests/test_config.py::test_env_overrides_and_rollback_restores_defaults
PASSED task/tests/test_config.py::test_no_hardcoded_config_values_in_solution
PASSED task/tests/test_deliverables.py::test_acceptance_criteria_mapping_table_complete
PASSED task/tests/test_deliverables.py::test_mutation_report_meets_threshold_and_columns
PASSED task/tests/test_deliverables.py::test_milestones_graph_and_checkpoints_present
PASSED task/tests/test_deliverables.py::test_audit_and_baseline_records_complete
PASSED task/tests/test_deliverables.py::test_licenses_and_upstream_provenance
PASSED task/tests/test_deliverables.py::test_harbor_manifest_environment_and_port_consistency
PASSED task/tests/test_migration.py::test_fresh_database_up_records_versions_and_schema
PASSED task/tests/test_migration.py::test_down_removes_all_tables_and_reup_succeeds
PASSED task/tests/test_migration.py::test_seed_is_deterministic_and_fictional
PASSED task/tests/test_migration.py::test_seed_down_clears_rows_without_dropping_schema
PASSED task/tests/test_migration.py::test_migration_verify_roundtrip_on_empty_database
PASSED task/tests/test_perf.py::test_summary_p95_latency_and_error_rate
PASSED task/tests/test_perf.py::test_detail_p95_and_two_query_budget
PASSED task/tests/test_query_path.py::test_summary_matches_observation_oracle
PASSED task/tests/test_query_path.py::test_unknown_patient_summary_returns_none
PASSED task/tests/test_query_path.py::test_refresh_single_patient_summary
PASSED task/tests/test_query_path.py::test_batch_summaries_empty_input_is_zero_queries
PASSED task/tests/test_query_path.py::test_detail_returns_bounded_sorted_recent_observations
PASSED task/tests/test_query_path.py::test_record_observation_updates_summary_and_last_ts
PASSED task/tests/test_query_path.py::test_record_observation_unknown_patient_raises
FAILED task/tests/test_api.py::test_summary_cache_hit_avoids_db_and_write_invalidates
FAILED task/tests/test_cache_layer.py::test_cache_is_configured_from_settings
FAILED task/tests/test_cache_layer.py::test_cache_hit_miss_and_exact_ttl_boundary
FAILED task/tests/test_cache_layer.py::test_cache_expires_after_ttl_not_before
FAILED task/tests/test_cache_layer.py::test_cache_lru_eviction_bounds_capacity
FAILED task/tests/test_cache_layer.py::test_cache_invalidate_and_clear - Asse...
FAILED task/tests/test_perf.py::test_batch_summaries_p95_and_query_budget - a...
FAILED task/tests/test_perf.py::test_batch_capacity_chunk_bound_at_scale - as...
FAILED task/tests/test_query_path.py::test_refresh_all_summaries_repairs_drifted_columns
FAILED task/tests/test_query_path.py::test_batch_summaries_single_query_and_missing_ids
FAILED task/tests/test_query_path.py::test_batch_summaries_chunking_bounds_parameters
11 failed, 32 passed in 6.67s
```
