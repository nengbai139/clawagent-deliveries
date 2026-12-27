# 变异测试报告（mutmut 2.5.1）

- 目标：`solution/migrate_and_backfill.py`
- 命令：`python3 -B -m mutmut run --no-progress --CI  # [tool.mutmut] paths_to_mutate=solution/migrate_and_backfill.py runner='bash scripts/run_mutation_tests.sh'`
- 判定阈值：存活数 <= 2 判通过
- 结果：total=204, killed=204, survived=0, other=0
- 结论：**通过**（存活 0 / 阈值 2）

## 按变异算子汇总

| 变异算子 | 被杀 | 存活 |
| --- | --- | --- |
| 字符串常量 | 111 | 0 |
| 布尔/取反 | 64 | 0 |
| 数值常量 | 28 | 0 |
| 逻辑运算 | 1 | 0 |
| **合计** | **204** | **0** |

## 逐条结果

| 变异编号 | 位置 | 变异算子 | 原始行 → 变异行 | 结果 |
| --- | --- | --- | --- | --- |
| `solution.migrate_and_backfill.py.<module>__mutmut_1` | `solution/migrate_and_backfill.py:26` | 字符串常量 | `"INSERT INTO tenants (id, name, status, created_at) "` → `"XXINSERT INTO tenants (id, name, status, created_at) XX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_2` | `solution/migrate_and_backfill.py:27` | 字符串常量 | `"VALUES (%s, %s, %s, %s) ON CONFLICT (id) DO NOTHING"` → `"XXVALUES (%s, %s, %s, %s) ON CONFLICT (id) DO NOTHINGXX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_3` | `solution/migrate_and_backfill.py:28` | 布尔/取反 | `INSERT_TENANT_SQL = (` → `INSERT_TENANT_SQL = None` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_4` | `solution/migrate_and_backfill.py:30` | 字符串常量 | `"INSERT INTO plans (id, tenant_id, code, unit_price, currency, created_at) "` → `"XXINSERT INTO plans (id, tenant_id, code, unit_price, currency, created_at) XX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_5` | `solution/migrate_and_backfill.py:31` | 字符串常量 | `"VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING"` → `"XXVALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHINGXX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_6` | `solution/migrate_and_backfill.py:32` | 布尔/取反 | `INSERT_PLAN_SQL = (` → `INSERT_PLAN_SQL = None` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_7` | `solution/migrate_and_backfill.py:34` | 字符串常量 | `"INSERT INTO users (id, tenant_id, email, created_at) "` → `"XXINSERT INTO users (id, tenant_id, email, created_at) XX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_8` | `solution/migrate_and_backfill.py:35` | 字符串常量 | `"VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING"` → `"XXVALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHINGXX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_9` | `solution/migrate_and_backfill.py:36` | 布尔/取反 | `INSERT_USER_SQL = (` → `INSERT_USER_SQL = None` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_10` | `solution/migrate_and_backfill.py:38` | 字符串常量 | `"INSERT INTO usage_events "` → `"XXINSERT INTO usage_events XX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_11` | `solution/migrate_and_backfill.py:39` | 字符串常量 | `"(id, tenant_id, event_id, user_id, plan_code, quantity, amount, currency, occurred_at, created_at) "` → `"XX(id, tenant_id, event_id, user_id, plan_code, quantity, amount, currency, occurred_at, created_at) XX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_12` | `solution/migrate_and_backfill.py:40` | 字符串常量 | `"VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "` → `"XXVALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) XX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_13` | `solution/migrate_and_backfill.py:41` | 字符串常量 | `"ON CONFLICT (tenant_id, event_id) DO NOTHING"` → `"XXON CONFLICT (tenant_id, event_id) DO NOTHINGXX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_14` | `solution/migrate_and_backfill.py:42` | 布尔/取反 | `INSERT_EVENT_SQL = (` → `INSERT_EVENT_SQL = None` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_15` | `solution/migrate_and_backfill.py:43` | 字符串常量 | `LOCK_TENANT_SQL = "SELECT id FROM tenants WHERE id = %s FOR UPDATE"` → `LOCK_TENANT_SQL = "XXSELECT id FROM tenants WHERE id = %s FOR UPDATEXX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_16` | `solution/migrate_and_backfill.py:43` | 字符串常量 | `LOCK_TENANT_SQL = "SELECT id FROM tenants WHERE id = %s FOR UPDATE"` → `LOCK_TENANT_SQL = None` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_17` | `solution/migrate_and_backfill.py:45` | 字符串常量 | `"SELECT DISTINCT tenant_id FROM usage_events ORDER BY tenant_id"` → `"XXSELECT DISTINCT tenant_id FROM usage_events ORDER BY tenant_idXX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_18` | `solution/migrate_and_backfill.py:46` | 布尔/取反 | `SELECT_TENANTS_WITH_EVENTS_SQL = (` → `SELECT_TENANTS_WITH_EVENTS_SQL = None` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_19` | `solution/migrate_and_backfill.py:48` | 字符串常量 | `"SELECT amount, currency FROM usage_events WHERE tenant_id = %s ORDER BY event_id"` → `"XXSELECT amount, currency FROM usage_events WHERE tenant_id = %s ORDER BY event_idXX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_20` | `solution/migrate_and_backfill.py:49` | 布尔/取反 | `SELECT_TENANT_EVENTS_SQL = (` → `SELECT_TENANT_EVENTS_SQL = None` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_21` | `solution/migrate_and_backfill.py:51` | 字符串常量 | `"INSERT INTO billing_runs "` → `"XXINSERT INTO billing_runs XX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_22` | `solution/migrate_and_backfill.py:52` | 字符串常量 | `"(id, tenant_id, period_start, period_end, event_count, total_amount, currency, status, created_at) "` → `"XX(id, tenant_id, period_start, period_end, event_count, total_amount, currency, status, created_at) XX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_23` | `solution/migrate_and_backfill.py:53` | 字符串常量 | `"VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "` → `"XXVALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) XX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_24` | `solution/migrate_and_backfill.py:54` | 字符串常量 | `"ON CONFLICT (tenant_id, period_start, period_end) DO UPDATE SET "` → `"XXON CONFLICT (tenant_id, period_start, period_end) DO UPDATE SET XX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_25` | `solution/migrate_and_backfill.py:55` | 字符串常量 | `"event_count = EXCLUDED.event_count, "` → `"XXevent_count = EXCLUDED.event_count, XX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_26` | `solution/migrate_and_backfill.py:56` | 字符串常量 | `"total_amount = EXCLUDED.total_amount, "` → `"XXtotal_amount = EXCLUDED.total_amount, XX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_27` | `solution/migrate_and_backfill.py:57` | 字符串常量 | `"currency = EXCLUDED.currency, "` → `"XXcurrency = EXCLUDED.currency, XX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_28` | `solution/migrate_and_backfill.py:58` | 字符串常量 | `"status = EXCLUDED.status"` → `"XXstatus = EXCLUDED.statusXX"` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_29` | `solution/migrate_and_backfill.py:59` | 布尔/取反 | `UPSERT_BILLING_SQL = (` → `UPSERT_BILLING_SQL = None` | killed |
| `solution.migrate_and_backfill.py.quantize_amount__mutmut_30` | `solution/migrate_and_backfill.py:64` | 数值常量 | `quantum = Decimal(10) ** (-scale)` → `quantum = Decimal(11) ** (-scale)` | killed |
| `solution.migrate_and_backfill.py.quantize_amount__mutmut_31` | `solution/migrate_and_backfill.py:64` | 布尔/取反 | `quantum = Decimal(10) ** (-scale)` → `quantum = Decimal(10) * (-scale)` | killed |
| `solution.migrate_and_backfill.py.quantize_amount__mutmut_32` | `solution/migrate_and_backfill.py:64` | 布尔/取反 | `quantum = Decimal(10) ** (-scale)` → `quantum = Decimal(10) ** (+scale)` | killed |
| `solution.migrate_and_backfill.py.quantize_amount__mutmut_33` | `solution/migrate_and_backfill.py:64` | 数值常量 | `quantum = Decimal(10) ** (-scale)` → `quantum = None` | killed |
| `solution.migrate_and_backfill.py.compute_amount__mutmut_34` | `solution/migrate_and_backfill.py:70` | 布尔/取反 | `raw = Decimal(str(quantity)) * Decimal(str(unit_price))` → `raw = Decimal(str(quantity)) / Decimal(str(unit_price))` | killed |
| `solution.migrate_and_backfill.py.compute_amount__mutmut_35` | `solution/migrate_and_backfill.py:70` | 布尔/取反 | `raw = Decimal(str(quantity)) * Decimal(str(unit_price))` → `raw = None` | killed |
| `solution.migrate_and_backfill.py.load_seed__mutmut_36` | `solution/migrate_and_backfill.py:75` | 字符串常量 | `with open(path, encoding="utf-8") as handle:` → `with open(path, encoding="XXutf-8XX") as handle:` | killed |
| `solution.migrate_and_backfill.py.load_seed__mutmut_37` | `solution/migrate_and_backfill.py:76` | 布尔/取反 | `data = json.load(handle)` → `data = None` | killed |
| `solution.migrate_and_backfill.py.load_seed__mutmut_38` | `solution/migrate_and_backfill.py:77` | 逻辑运算 | `if not isinstance(data, dict):` → `if  isinstance(data, dict):` | killed |
| `solution.migrate_and_backfill.py.load_seed__mutmut_39` | `solution/migrate_and_backfill.py:78` | 字符串常量 | `raise ValueError("seed 文件顶层必须是 JSON object")` → `raise ValueError("XXseed 文件顶层必须是 JSON objectXX")` | killed |
| `solution.migrate_and_backfill.py.build_plan_index__mutmut_40` | `solution/migrate_and_backfill.py:86` | 布尔/取反 | `index: dict[tuple[str, str], tuple[Decimal, str]] = {}` → `index: dict[tuple[str, str], tuple[Decimal, str]] = None` | killed |
| `solution.migrate_and_backfill.py.build_plan_index__mutmut_41` | `solution/migrate_and_backfill.py:88` | 字符串常量 | `price = quantize_amount(plan["unit_price"], scale)` → `price = quantize_amount(plan["XXunit_priceXX"], scale)` | killed |
| `solution.migrate_and_backfill.py.build_plan_index__mutmut_42` | `solution/migrate_and_backfill.py:88` | 字符串常量 | `price = quantize_amount(plan["unit_price"], scale)` → `price = None` | killed |
| `solution.migrate_and_backfill.py.build_plan_index__mutmut_43` | `solution/migrate_and_backfill.py:89` | 字符串常量 | `index[(str(plan["tenant_id"]), str(plan["code"]))] = (price, str(plan["currency"]))` → `index[(str(plan["XXtenant_idXX"]), str(plan["code"]))] = (price, str(plan["currency"]))` | killed |
| `solution.migrate_and_backfill.py.build_plan_index__mutmut_44` | `solution/migrate_and_backfill.py:89` | 字符串常量 | `index[(str(plan["tenant_id"]), str(plan["code"]))] = (price, str(plan["currency"]))` → `index[(str(plan["tenant_id"]), str(plan["XXcodeXX"]))] = (price, str(plan["currency"]))` | killed |
| `solution.migrate_and_backfill.py.build_plan_index__mutmut_45` | `solution/migrate_and_backfill.py:89` | 字符串常量 | `index[(str(plan["tenant_id"]), str(plan["code"]))] = (price, str(plan["currency"]))` → `index[(str(plan["tenant_id"]), str(plan["code"]))] = (price, str(plan["XXcurrencyXX"]))` | killed |
| `solution.migrate_and_backfill.py.build_plan_index__mutmut_46` | `solution/migrate_and_backfill.py:89` | 字符串常量 | `index[(str(plan["tenant_id"]), str(plan["code"]))] = (price, str(plan["currency"]))` → `index[(str(plan["tenant_id"]), str(plan["code"]))] = None` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_47` | `solution/migrate_and_backfill.py:99` | 布尔/取反 | `seen: set[tuple[str, str]] = set()` → `seen: set[tuple[str, str]] = None` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_48` | `solution/migrate_and_backfill.py:100` | 布尔/取反 | `prepared: list[dict[str, Any]] = []` → `prepared: list[dict[str, Any]] = None` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_49` | `solution/migrate_and_backfill.py:101` | 数值常量 | `duplicates = 0` → `duplicates = 1` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_50` | `solution/migrate_and_backfill.py:101` | 数值常量 | `duplicates = 0` → `duplicates = None` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_51` | `solution/migrate_and_backfill.py:102` | 数值常量 | `errors = 0` → `errors = 1` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_52` | `solution/migrate_and_backfill.py:102` | 数值常量 | `errors = 0` → `errors = None` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_53` | `solution/migrate_and_backfill.py:105` | 字符串常量 | `tenant_id = str(raw["tenant_id"])` → `tenant_id = str(raw["XXtenant_idXX"])` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_54` | `solution/migrate_and_backfill.py:105` | 字符串常量 | `tenant_id = str(raw["tenant_id"])` → `tenant_id = None` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_55` | `solution/migrate_and_backfill.py:106` | 字符串常量 | `event_id = str(raw["event_id"])` → `event_id = str(raw["XXevent_idXX"])` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_56` | `solution/migrate_and_backfill.py:106` | 字符串常量 | `event_id = str(raw["event_id"])` → `event_id = None` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_57` | `solution/migrate_and_backfill.py:107` | 字符串常量 | `plan_code = str(raw["plan_code"])` → `plan_code = str(raw["XXplan_codeXX"])` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_58` | `solution/migrate_and_backfill.py:107` | 字符串常量 | `plan_code = str(raw["plan_code"])` → `plan_code = None` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_59` | `solution/migrate_and_backfill.py:108` | 字符串常量 | `quantity = Decimal(str(raw["quantity"]))` → `quantity = Decimal(str(raw["XXquantityXX"]))` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_60` | `solution/migrate_and_backfill.py:108` | 字符串常量 | `quantity = Decimal(str(raw["quantity"]))` → `quantity = None` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_61` | `solution/migrate_and_backfill.py:109` | 字符串常量 | `occurred_at = str(raw["occurred_at"])` → `occurred_at = str(raw["XXoccurred_atXX"])` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_62` | `solution/migrate_and_backfill.py:109` | 字符串常量 | `occurred_at = str(raw["occurred_at"])` → `occurred_at = None` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_63` | `solution/migrate_and_backfill.py:110` | 布尔/取反 | `if quantity <= 0:` → `if quantity < 0:` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_64` | `solution/migrate_and_backfill.py:110` | 数值常量 | `if quantity <= 0:` → `if quantity <= 1:` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_65` | `solution/migrate_and_backfill.py:112` | 布尔/取反 | `unit_price, currency = plan_index[(tenant_id, plan_code)]` → `unit_price, currency = None` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_66` | `solution/migrate_and_backfill.py:114` | 布尔/取反 | `errors += 1` → `errors = 1` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_67` | `solution/migrate_and_backfill.py:114` | 布尔/取反 | `errors += 1` → `errors -= 1` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_68` | `solution/migrate_and_backfill.py:114` | 数值常量 | `errors += 1` → `errors += 2` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_69` | `solution/migrate_and_backfill.py:115` | 布尔/取反 | `continue` → `break` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_70` | `solution/migrate_and_backfill.py:116` | 布尔/取反 | `key = (tenant_id, event_id)` → `key = None` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_71` | `solution/migrate_and_backfill.py:117` | 布尔/取反 | `if key in seen:` → `if key not in seen:` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_72` | `solution/migrate_and_backfill.py:118` | 布尔/取反 | `duplicates += 1` → `duplicates = 1` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_73` | `solution/migrate_and_backfill.py:118` | 布尔/取反 | `duplicates += 1` → `duplicates -= 1` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_74` | `solution/migrate_and_backfill.py:118` | 数值常量 | `duplicates += 1` → `duplicates += 2` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_75` | `solution/migrate_and_backfill.py:119` | 布尔/取反 | `continue` → `break` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_76` | `solution/migrate_and_backfill.py:121` | 字符串常量 | `user_id = raw.get("user_id")` → `user_id = raw.get("XXuser_idXX")` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_77` | `solution/migrate_and_backfill.py:121` | 字符串常量 | `user_id = raw.get("user_id")` → `user_id = None` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_78` | `solution/migrate_and_backfill.py:124` | 字符串常量 | `"id": f"evt:{tenant_id}:{event_id}",` → `"XXidXX": f"evt:{tenant_id}:{event_id}",` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_79` | `solution/migrate_and_backfill.py:124` | 字符串常量 | `"id": f"evt:{tenant_id}:{event_id}",` → `"id": f"XXevt:{tenant_id}:{event_id}XX",` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_80` | `solution/migrate_and_backfill.py:125` | 字符串常量 | `"tenant_id": tenant_id,` → `"XXtenant_idXX": tenant_id,` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_81` | `solution/migrate_and_backfill.py:126` | 字符串常量 | `"event_id": event_id,` → `"XXevent_idXX": event_id,` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_82` | `solution/migrate_and_backfill.py:127` | 字符串常量 | `"user_id": None if user_id is None else str(user_id),` → `"XXuser_idXX": None if user_id is None else str(user_id),` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_83` | `solution/migrate_and_backfill.py:127` | 布尔/取反 | `"user_id": None if user_id is None else str(user_id),` → `"user_id": None if user_id is not None else str(user_id),` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_84` | `solution/migrate_and_backfill.py:128` | 字符串常量 | `"plan_code": plan_code,` → `"XXplan_codeXX": plan_code,` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_85` | `solution/migrate_and_backfill.py:129` | 字符串常量 | `"quantity": quantity,` → `"XXquantityXX": quantity,` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_86` | `solution/migrate_and_backfill.py:130` | 字符串常量 | `"amount": compute_amount(quantity, unit_price, scale),` → `"XXamountXX": compute_amount(quantity, unit_price, scale),` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_87` | `solution/migrate_and_backfill.py:131` | 字符串常量 | `"currency": currency,` → `"XXcurrencyXX": currency,` | killed |
| `solution.migrate_and_backfill.py.prepare_events__mutmut_88` | `solution/migrate_and_backfill.py:132` | 字符串常量 | `"occurred_at": occurred_at,` → `"XXoccurred_atXX": occurred_at,` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_89` | `solution/migrate_and_backfill.py:142` | 布尔/取反 | `created_at = settings.period_start` → `created_at = None` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_90` | `solution/migrate_and_backfill.py:143` | 字符串常量 | `counts = {"tenants": 0, "plans": 0, "users": 0}` → `counts = {"XXtenantsXX": 0, "plans": 0, "users": 0}` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_91` | `solution/migrate_and_backfill.py:143` | 数值常量 | `counts = {"tenants": 0, "plans": 0, "users": 0}` → `counts = {"tenants": 1, "plans": 0, "users": 0}` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_92` | `solution/migrate_and_backfill.py:143` | 字符串常量 | `counts = {"tenants": 0, "plans": 0, "users": 0}` → `counts = {"tenants": 0, "XXplansXX": 0, "users": 0}` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_93` | `solution/migrate_and_backfill.py:143` | 数值常量 | `counts = {"tenants": 0, "plans": 0, "users": 0}` → `counts = {"tenants": 0, "plans": 1, "users": 0}` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_94` | `solution/migrate_and_backfill.py:143` | 字符串常量 | `counts = {"tenants": 0, "plans": 0, "users": 0}` → `counts = {"tenants": 0, "plans": 0, "XXusersXX": 0}` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_95` | `solution/migrate_and_backfill.py:143` | 数值常量 | `counts = {"tenants": 0, "plans": 0, "users": 0}` → `counts = {"tenants": 0, "plans": 0, "users": 1}` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_96` | `solution/migrate_and_backfill.py:143` | 字符串常量 | `counts = {"tenants": 0, "plans": 0, "users": 0}` → `counts = None` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_97` | `solution/migrate_and_backfill.py:144` | 字符串常量 | `for tenant in seed.get("tenants", []):` → `for tenant in seed.get("XXtenantsXX", []):` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_98` | `solution/migrate_and_backfill.py:145` | 字符串常量 | `counts["tenants"] += db.execute(` → `counts["XXtenantsXX"] += db.execute(` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_99` | `solution/migrate_and_backfill.py:145` | 布尔/取反 | `counts["tenants"] += db.execute(` → `counts["tenants"] = db.execute(` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_100` | `solution/migrate_and_backfill.py:145` | 布尔/取反 | `counts["tenants"] += db.execute(` → `counts["tenants"] -= db.execute(` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_101` | `solution/migrate_and_backfill.py:147` | 字符串常量 | `(str(tenant["id"]), str(tenant["name"]), str(tenant["status"]), created_at),` → `(str(tenant["XXidXX"]), str(tenant["name"]), str(tenant["status"]), created_at),` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_102` | `solution/migrate_and_backfill.py:147` | 字符串常量 | `(str(tenant["id"]), str(tenant["name"]), str(tenant["status"]), created_at),` → `(str(tenant["id"]), str(tenant["XXnameXX"]), str(tenant["status"]), created_at),` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_103` | `solution/migrate_and_backfill.py:147` | 字符串常量 | `(str(tenant["id"]), str(tenant["name"]), str(tenant["status"]), created_at),` → `(str(tenant["id"]), str(tenant["name"]), str(tenant["XXstatusXX"]), created_at),` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_104` | `solution/migrate_and_backfill.py:149` | 字符串常量 | `for plan in seed.get("plans", []):` → `for plan in seed.get("XXplansXX", []):` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_105` | `solution/migrate_and_backfill.py:150` | 字符串常量 | `counts["plans"] += db.execute(` → `counts["XXplansXX"] += db.execute(` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_106` | `solution/migrate_and_backfill.py:150` | 布尔/取反 | `counts["plans"] += db.execute(` → `counts["plans"] = db.execute(` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_107` | `solution/migrate_and_backfill.py:150` | 布尔/取反 | `counts["plans"] += db.execute(` → `counts["plans"] -= db.execute(` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_108` | `solution/migrate_and_backfill.py:153` | 字符串常量 | `str(plan["id"]),` → `str(plan["XXidXX"]),` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_109` | `solution/migrate_and_backfill.py:154` | 字符串常量 | `str(plan["tenant_id"]),` → `str(plan["XXtenant_idXX"]),` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_110` | `solution/migrate_and_backfill.py:155` | 字符串常量 | `str(plan["code"]),` → `str(plan["XXcodeXX"]),` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_111` | `solution/migrate_and_backfill.py:156` | 字符串常量 | `quantize_amount(plan["unit_price"], settings.amount_scale),` → `quantize_amount(plan["XXunit_priceXX"], settings.amount_scale),` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_112` | `solution/migrate_and_backfill.py:157` | 字符串常量 | `str(plan["currency"]),` → `str(plan["XXcurrencyXX"]),` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_113` | `solution/migrate_and_backfill.py:161` | 字符串常量 | `for user in seed.get("users", []):` → `for user in seed.get("XXusersXX", []):` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_114` | `solution/migrate_and_backfill.py:162` | 字符串常量 | `counts["users"] += db.execute(` → `counts["XXusersXX"] += db.execute(` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_115` | `solution/migrate_and_backfill.py:162` | 布尔/取反 | `counts["users"] += db.execute(` → `counts["users"] = db.execute(` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_116` | `solution/migrate_and_backfill.py:162` | 布尔/取反 | `counts["users"] += db.execute(` → `counts["users"] -= db.execute(` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_117` | `solution/migrate_and_backfill.py:164` | 字符串常量 | `(str(user["id"]), str(user["tenant_id"]), str(user["email"]), created_at),` → `(str(user["XXidXX"]), str(user["tenant_id"]), str(user["email"]), created_at),` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_118` | `solution/migrate_and_backfill.py:164` | 字符串常量 | `(str(user["id"]), str(user["tenant_id"]), str(user["email"]), created_at),` → `(str(user["id"]), str(user["XXtenant_idXX"]), str(user["email"]), created_at),` | killed |
| `solution.migrate_and_backfill.py.upsert_dimensions__mutmut_119` | `solution/migrate_and_backfill.py:164` | 字符串常量 | `(str(user["id"]), str(user["tenant_id"]), str(user["email"]), created_at),` → `(str(user["id"]), str(user["tenant_id"]), str(user["XXemailXX"]), created_at),` | killed |
| `solution.migrate_and_backfill.py.migrate_up__mutmut_120` | `solution/migrate_and_backfill.py:171` | 字符串常量 | `script = settings.up_sql_path.read_text(encoding="utf-8")` → `script = settings.up_sql_path.read_text(encoding="XXutf-8XX")` | killed |
| `solution.migrate_and_backfill.py.migrate_up__mutmut_121` | `solution/migrate_and_backfill.py:171` | 字符串常量 | `script = settings.up_sql_path.read_text(encoding="utf-8")` → `script = None` | killed |
| `solution.migrate_and_backfill.py.migrate_down__mutmut_122` | `solution/migrate_and_backfill.py:179` | 字符串常量 | `script = settings.down_sql_path.read_text(encoding="utf-8")` → `script = settings.down_sql_path.read_text(encoding="XXutf-8XX")` | killed |
| `solution.migrate_and_backfill.py.migrate_down__mutmut_123` | `solution/migrate_and_backfill.py:179` | 字符串常量 | `script = settings.down_sql_path.read_text(encoding="utf-8")` → `script = None` | killed |
| `solution.migrate_and_backfill.py._upsert_billing_runs__mutmut_124` | `solution/migrate_and_backfill.py:187` | 布尔/取反 | `tenant_rows = db.fetchall(SELECT_TENANTS_WITH_EVENTS_SQL)` → `tenant_rows = None` | killed |
| `solution.migrate_and_backfill.py._upsert_billing_runs__mutmut_125` | `solution/migrate_and_backfill.py:189` | 布尔/取反 | `locked = db.fetchone(LOCK_TENANT_SQL, (tenant_id,))` → `locked = None` | killed |
| `solution.migrate_and_backfill.py._upsert_billing_runs__mutmut_126` | `solution/migrate_and_backfill.py:190` | 布尔/取反 | `if locked is None:` → `if locked is not None:` | killed |
| `solution.migrate_and_backfill.py._upsert_billing_runs__mutmut_127` | `solution/migrate_and_backfill.py:192` | 布尔/取反 | `event_rows = db.fetchall(SELECT_TENANT_EVENTS_SQL, (tenant_id,))` → `event_rows = None` | killed |
| `solution.migrate_and_backfill.py._upsert_billing_runs__mutmut_128` | `solution/migrate_and_backfill.py:193` | 数值常量 | `total = Decimal(0)` → `total = Decimal(1)` | killed |
| `solution.migrate_and_backfill.py._upsert_billing_runs__mutmut_129` | `solution/migrate_and_backfill.py:193` | 数值常量 | `total = Decimal(0)` → `total = None` | killed |
| `solution.migrate_and_backfill.py._upsert_billing_runs__mutmut_130` | `solution/migrate_and_backfill.py:194` | 数值常量 | `currency = str(event_rows[0][1]).strip()` → `currency = str(event_rows[1][1]).strip()` | killed |
| `solution.migrate_and_backfill.py._upsert_billing_runs__mutmut_131` | `solution/migrate_and_backfill.py:194` | 数值常量 | `currency = str(event_rows[0][1]).strip()` → `currency = str(event_rows[0][2]).strip()` | killed |
| `solution.migrate_and_backfill.py._upsert_billing_runs__mutmut_132` | `solution/migrate_and_backfill.py:194` | 数值常量 | `currency = str(event_rows[0][1]).strip()` → `currency = None` | killed |
| `solution.migrate_and_backfill.py._upsert_billing_runs__mutmut_133` | `solution/migrate_and_backfill.py:196` | 布尔/取反 | `total += quantize_amount(amount, settings.amount_scale)` → `total = quantize_amount(amount, settings.amount_scale)` | killed |
| `solution.migrate_and_backfill.py._upsert_billing_runs__mutmut_134` | `solution/migrate_and_backfill.py:196` | 布尔/取反 | `total += quantize_amount(amount, settings.amount_scale)` → `total -= quantize_amount(amount, settings.amount_scale)` | killed |
| `solution.migrate_and_backfill.py._upsert_billing_runs__mutmut_135` | `solution/migrate_and_backfill.py:197` | 布尔/取反 | `total = quantize_amount(total, settings.amount_scale)` → `total = None` | killed |
| `solution.migrate_and_backfill.py._upsert_billing_runs__mutmut_136` | `solution/migrate_and_backfill.py:198` | 字符串常量 | `run_id = f"br:{tenant_id}:{settings.period_start}"` → `run_id = f"XXbr:{tenant_id}:{settings.period_start}XX"` | killed |
| `solution.migrate_and_backfill.py._upsert_billing_runs__mutmut_137` | `solution/migrate_and_backfill.py:198` | 字符串常量 | `run_id = f"br:{tenant_id}:{settings.period_start}"` → `run_id = None` | killed |
| `solution.migrate_and_backfill.py._upsert_billing_runs__mutmut_138` | `solution/migrate_and_backfill.py:209` | 字符串常量 | `"completed",` → `"XXcompletedXX",` | killed |
| `solution.migrate_and_backfill.py._upsert_billing_runs__mutmut_139` | `solution/migrate_and_backfill.py:213` | 字符串常量 | `return db.count_rows("billing_runs")` → `return db.count_rows("XXbilling_runsXX")` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_140` | `solution/migrate_and_backfill.py:222` | 字符串常量 | `plan_index = build_plan_index(seed.get("plans", []), settings.amount_scale)` → `plan_index = build_plan_index(seed.get("XXplansXX", []), settings.amount_scale)` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_141` | `solution/migrate_and_backfill.py:222` | 字符串常量 | `plan_index = build_plan_index(seed.get("plans", []), settings.amount_scale)` → `plan_index = None` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_142` | `solution/migrate_and_backfill.py:224` | 字符串常量 | `seed.get("usage_events", []), plan_index, settings.amount_scale` → `seed.get("XXusage_eventsXX", []), plan_index, settings.amount_scale` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_143` | `solution/migrate_and_backfill.py:225` | 布尔/取反 | `prepared, input_duplicates, errors = prepare_events(` → `prepared, input_duplicates, errors = None` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_144` | `solution/migrate_and_backfill.py:226` | 布尔/取反 | `dimensions = upsert_dimensions(db, seed, settings)` → `dimensions = None` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_145` | `solution/migrate_and_backfill.py:228` | 数值常量 | `inserted = 0` → `inserted = 1` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_146` | `solution/migrate_and_backfill.py:228` | 数值常量 | `inserted = 0` → `inserted = None` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_147` | `solution/migrate_and_backfill.py:229` | 数值常量 | `db_duplicates = 0` → `db_duplicates = 1` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_148` | `solution/migrate_and_backfill.py:229` | 数值常量 | `db_duplicates = 0` → `db_duplicates = None` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_149` | `solution/migrate_and_backfill.py:230` | 数值常量 | `batches = 0` → `batches = 1` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_150` | `solution/migrate_and_backfill.py:230` | 数值常量 | `batches = 0` → `batches = None` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_151` | `solution/migrate_and_backfill.py:231` | 数值常量 | `for start in range(0, len(prepared), settings.batch_size):` → `for start in range(1, len(prepared), settings.batch_size):` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_152` | `solution/migrate_and_backfill.py:232` | 布尔/取反 | `chunk = prepared[start : start + settings.batch_size]` → `chunk = prepared[start : start - settings.batch_size]` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_153` | `solution/migrate_and_backfill.py:232` | 布尔/取反 | `chunk = prepared[start : start + settings.batch_size]` → `chunk = None` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_154` | `solution/migrate_and_backfill.py:233` | 布尔/取反 | `batches += 1` → `batches = 1` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_155` | `solution/migrate_and_backfill.py:233` | 布尔/取反 | `batches += 1` → `batches -= 1` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_156` | `solution/migrate_and_backfill.py:233` | 数值常量 | `batches += 1` → `batches += 2` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_157` | `solution/migrate_and_backfill.py:238` | 字符串常量 | `event["id"],` → `event["XXidXX"],` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_158` | `solution/migrate_and_backfill.py:239` | 字符串常量 | `event["tenant_id"],` → `event["XXtenant_idXX"],` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_159` | `solution/migrate_and_backfill.py:240` | 字符串常量 | `event["event_id"],` → `event["XXevent_idXX"],` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_160` | `solution/migrate_and_backfill.py:241` | 字符串常量 | `event["user_id"],` → `event["XXuser_idXX"],` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_161` | `solution/migrate_and_backfill.py:242` | 字符串常量 | `event["plan_code"],` → `event["XXplan_codeXX"],` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_162` | `solution/migrate_and_backfill.py:243` | 字符串常量 | `event["quantity"],` → `event["XXquantityXX"],` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_163` | `solution/migrate_and_backfill.py:244` | 字符串常量 | `event["amount"],` → `event["XXamountXX"],` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_164` | `solution/migrate_and_backfill.py:245` | 字符串常量 | `event["currency"],` → `event["XXcurrencyXX"],` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_165` | `solution/migrate_and_backfill.py:246` | 字符串常量 | `event["occurred_at"],` → `event["XXoccurred_atXX"],` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_166` | `solution/migrate_and_backfill.py:247` | 字符串常量 | `event["occurred_at"],` → `event["XXoccurred_atXX"],` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_167` | `solution/migrate_and_backfill.py:249` | 布尔/取反 | `affected = db.execute(` → `affected = None` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_168` | `solution/migrate_and_backfill.py:251` | 布尔/取反 | `inserted += 1` → `inserted = 1` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_169` | `solution/migrate_and_backfill.py:251` | 布尔/取反 | `inserted += 1` → `inserted -= 1` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_170` | `solution/migrate_and_backfill.py:251` | 数值常量 | `inserted += 1` → `inserted += 2` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_171` | `solution/migrate_and_backfill.py:253` | 布尔/取反 | `db_duplicates += 1` → `db_duplicates = 1` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_172` | `solution/migrate_and_backfill.py:253` | 布尔/取反 | `db_duplicates += 1` → `db_duplicates -= 1` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_173` | `solution/migrate_and_backfill.py:253` | 数值常量 | `db_duplicates += 1` → `db_duplicates += 2` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_174` | `solution/migrate_and_backfill.py:255` | 布尔/取反 | `billing_runs = _upsert_billing_runs(db, settings)` → `billing_runs = None` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_175` | `solution/migrate_and_backfill.py:262` | 字符串常量 | `"backend": db.backend_name,` → `"XXbackendXX": db.backend_name,` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_176` | `solution/migrate_and_backfill.py:263` | 字符串常量 | `"inserted": inserted,` → `"XXinsertedXX": inserted,` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_177` | `solution/migrate_and_backfill.py:264` | 字符串常量 | `"duplicates_skipped": input_duplicates + db_duplicates,` → `"XXduplicates_skippedXX": input_duplicates + db_duplicates,` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_178` | `solution/migrate_and_backfill.py:264` | 布尔/取反 | `"duplicates_skipped": input_duplicates + db_duplicates,` → `"duplicates_skipped": input_duplicates - db_duplicates,` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_179` | `solution/migrate_and_backfill.py:265` | 字符串常量 | `"errors": errors,` → `"XXerrorsXX": errors,` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_180` | `solution/migrate_and_backfill.py:266` | 字符串常量 | `"batches": batches,` → `"XXbatchesXX": batches,` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_181` | `solution/migrate_and_backfill.py:267` | 字符串常量 | `"billing_runs": billing_runs,` → `"XXbilling_runsXX": billing_runs,` | killed |
| `solution.migrate_and_backfill.py.backfill__mutmut_182` | `solution/migrate_and_backfill.py:268` | 字符串常量 | `"dimensions_inserted": dimensions,` → `"XXdimensions_insertedXX": dimensions,` | killed |
| `solution.migrate_and_backfill.py.run__mutmut_183` | `solution/migrate_and_backfill.py:278` | 布尔/取反 | `own_connection = db is None` → `own_connection = db is not None` | killed |
| `solution.migrate_and_backfill.py.run__mutmut_184` | `solution/migrate_and_backfill.py:278` | 布尔/取反 | `own_connection = db is None` → `own_connection = None` | killed |
| `solution.migrate_and_backfill.py.run__mutmut_185` | `solution/migrate_and_backfill.py:279` | 布尔/取反 | `connection = connect(settings) if own_connection else db` → `connection = None` | killed |
| `solution.migrate_and_backfill.py.run__mutmut_186` | `solution/migrate_and_backfill.py:281` | 布尔/取反 | `tables = migrate_up(connection, settings)` → `tables = None` | killed |
| `solution.migrate_and_backfill.py.run__mutmut_187` | `solution/migrate_and_backfill.py:282` | 布尔/取反 | `payload = load_seed(settings.seed_path) if seed is None else dict(seed)` → `payload = load_seed(settings.seed_path) if seed is not None else dict(seed)` | killed |
| `solution.migrate_and_backfill.py.run__mutmut_188` | `solution/migrate_and_backfill.py:282` | 布尔/取反 | `payload = load_seed(settings.seed_path) if seed is None else dict(seed)` → `payload = None` | killed |
| `solution.migrate_and_backfill.py.run__mutmut_189` | `solution/migrate_and_backfill.py:283` | 布尔/取反 | `result = backfill(connection, payload, settings)` → `result = None` | killed |
| `solution.migrate_and_backfill.py.run__mutmut_190` | `solution/migrate_and_backfill.py:284` | 字符串常量 | `result["tables"] = tables` → `result["XXtablesXX"] = tables` | killed |
| `solution.migrate_and_backfill.py.run__mutmut_191` | `solution/migrate_and_backfill.py:284` | 布尔/取反 | `result["tables"] = tables` → `result["tables"] = None` | killed |
| `solution.migrate_and_backfill.py.main__mutmut_192` | `solution/migrate_and_backfill.py:292` | 布尔/取反 | `settings = PipelineSettings.from_env()` → `settings = None` | killed |
| `solution.migrate_and_backfill.py.main__mutmut_193` | `solution/migrate_and_backfill.py:293` | 布尔/取反 | `result = run(settings)` → `result = None` | killed |
| `solution.migrate_and_backfill.py.main__mutmut_194` | `solution/migrate_and_backfill.py:294` | 字符串常量 | `print(f"migrate: {result['tables']} tables created")` → `print(f"migrate: {result['XXtablesXX']} tables created")` | killed |
| `solution.migrate_and_backfill.py.main__mutmut_195` | `solution/migrate_and_backfill.py:294` | 字符串常量 | `print(f"migrate: {result['tables']} tables created")` → `print(f"XXmigrate: {result['tables']} tables createdXX")` | killed |
| `solution.migrate_and_backfill.py.main__mutmut_196` | `solution/migrate_and_backfill.py:296` | 字符串常量 | `f"backfill: {result['inserted']} rows inserted, "` → `f"backfill: {result['XXinsertedXX']} rows inserted, "` | killed |
| `solution.migrate_and_backfill.py.main__mutmut_197` | `solution/migrate_and_backfill.py:296` | 字符串常量 | `f"backfill: {result['inserted']} rows inserted, "` → `f"XXbackfill: {result['inserted']} rows inserted, XX"` | killed |
| `solution.migrate_and_backfill.py.main__mutmut_198` | `solution/migrate_and_backfill.py:297` | 字符串常量 | `f"{result['duplicates_skipped']} duplicates skipped, "` → `f"{result['XXduplicates_skippedXX']} duplicates skipped, "` | killed |
| `solution.migrate_and_backfill.py.main__mutmut_199` | `solution/migrate_and_backfill.py:297` | 字符串常量 | `f"{result['duplicates_skipped']} duplicates skipped, "` → `f"XX{result['duplicates_skipped']} duplicates skipped, XX"` | killed |
| `solution.migrate_and_backfill.py.main__mutmut_200` | `solution/migrate_and_backfill.py:298` | 字符串常量 | `f"{result['errors']} errors"` → `f"{result['XXerrorsXX']} errors"` | killed |
| `solution.migrate_and_backfill.py.main__mutmut_201` | `solution/migrate_and_backfill.py:298` | 字符串常量 | `f"{result['errors']} errors"` → `f"XX{result['errors']} errorsXX"` | killed |
| `solution.migrate_and_backfill.py.main__mutmut_202` | `solution/migrate_and_backfill.py:300` | 数值常量 | `return 0` → `return 1` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_203` | `solution/migrate_and_backfill.py:303` | 布尔/取反 | `if __name__ == "__main__":` → `if __name__ != "__main__":` | killed |
| `solution.migrate_and_backfill.py.<module>__mutmut_204` | `solution/migrate_and_backfill.py:303` | 字符串常量 | `if __name__ == "__main__":` → `if __name__ == "XX__main__XX":` | killed |
