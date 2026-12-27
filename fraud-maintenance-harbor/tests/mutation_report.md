# 变异测试报告（mutation_report.md）

- 工具: mutmut 3.10.0
- 命令: `cd fraud-maintenance-harbor && mutmut run --max-children 4`
- 被变异源码: `solution/scoring_engine.py`
- 测试选择: `tests/test_scoring.py`（6 个判分场景）
- 环境: Python 3.12.3 / pytest 9.2.0 / SQLite 3.45.1 / Linux
- 变异算子配置（`pyproject.toml [tool.mutmut]`）: `disable_mutation_types = ["name", "string.upper", "string.lower", "string.wrap", "keyword", "argument.keyword"]`
- 总变异体数: 265
- 已杀灭: 237
- 存活: 28
- 杀灭率: 89.43%
- 状态取值: killed = 已杀灭（是）；survived = 存活（否）

| 变异体 | 状态 | 杀灭与否 |
| --- | --- | --- |
| solution.scoring_engine.x__parse_timestamp__mutmut_1 | survived | 否 |
| solution.scoring_engine.x__parse_timestamp__mutmut_2 | killed | 是 |
| solution.scoring_engine.x__parse_timestamp__mutmut_3 | killed | 是 |
| solution.scoring_engine.x__parse_timestamp__mutmut_4 | survived | 否 |
| solution.scoring_engine.x__parse_timestamp__mutmut_5 | killed | 是 |
| solution.scoring_engine.x__parse_timestamp__mutmut_6 | survived | 否 |
| solution.scoring_engine.x__parse_timestamp__mutmut_7 | killed | 是 |
| solution.scoring_engine.x__parse_timestamp__mutmut_8 | killed | 是 |
| solution.scoring_engine.x__parse_timestamp__mutmut_9 | killed | 是 |
| solution.scoring_engine.x__parse_timestamp__mutmut_10 | killed | 是 |
| solution.scoring_engine.x__parse_timestamp__mutmut_11 | killed | 是 |
| solution.scoring_engine.x__parse_timestamp__mutmut_12 | killed | 是 |
| solution.scoring_engine.x__parse_timestamp__mutmut_13 | killed | 是 |
| solution.scoring_engine.x__parse_timestamp__mutmut_14 | killed | 是 |
| solution.scoring_engine.x__parse_timestamp__mutmut_15 | killed | 是 |
| solution.scoring_engine.x__parse_timestamp__mutmut_16 | survived | 否 |
| solution.scoring_engine.x__format_timestamp__mutmut_1 | killed | 是 |
| solution.scoring_engine.x__format_timestamp__mutmut_2 | killed | 是 |
| solution.scoring_engine.x__require_non_negative_int__mutmut_1 | killed | 是 |
| solution.scoring_engine.x__require_non_negative_int__mutmut_2 | killed | 是 |
| solution.scoring_engine.x__require_non_negative_int__mutmut_3 | killed | 是 |
| solution.scoring_engine.x__require_non_negative_int__mutmut_4 | killed | 是 |
| solution.scoring_engine.x__require_non_negative_int__mutmut_5 | killed | 是 |
| solution.scoring_engine.x__require_non_negative_int__mutmut_6 | survived | 否 |
| solution.scoring_engine.x_decision_for_score__mutmut_1 | killed | 是 |
| solution.scoring_engine.x_decision_for_score__mutmut_2 | killed | 是 |
| solution.scoring_engine.x_decision_for_score__mutmut_3 | survived | 否 |
| solution.scoring_engine.x_decision_for_score__mutmut_4 | killed | 是 |
| solution.scoring_engine.x_decision_for_score__mutmut_5 | killed | 是 |
| solution.scoring_engine.x_decision_for_score__mutmut_6 | killed | 是 |
| solution.scoring_engine.x_decision_for_score__mutmut_7 | killed | 是 |
| solution.scoring_engine.x_decision_for_score__mutmut_8 | survived | 否 |
| solution.scoring_engine.x_decision_for_score__mutmut_9 | killed | 是 |
| solution.scoring_engine.x_decision_for_score__mutmut_10 | killed | 是 |
| solution.scoring_engine.x_decision_for_score__mutmut_11 | killed | 是 |
| solution.scoring_engine.x__load_active_rules__mutmut_1 | killed | 是 |
| solution.scoring_engine.x__load_active_rules__mutmut_2 | killed | 是 |
| solution.scoring_engine.x__load_active_rules__mutmut_3 | killed | 是 |
| solution.scoring_engine.x__load_active_rules__mutmut_4 | killed | 是 |
| solution.scoring_engine.x__load_active_rules__mutmut_5 | killed | 是 |
| solution.scoring_engine.x__load_active_rules__mutmut_6 | killed | 是 |
| solution.scoring_engine.x__load_active_rules__mutmut_7 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_1 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_2 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_3 | survived | 否 |
| solution.scoring_engine.x_apply_rule__mutmut_4 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_5 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_6 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_7 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_8 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_9 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_10 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_11 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_12 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_13 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_14 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_15 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_16 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_17 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_18 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_19 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_20 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_21 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_22 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_23 | killed | 是 |
| solution.scoring_engine.x_apply_rule__mutmut_24 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_1 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_2 | survived | 否 |
| solution.scoring_engine.x_aggregate_risk__mutmut_3 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_4 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_5 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_6 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_7 | survived | 否 |
| solution.scoring_engine.x_aggregate_risk__mutmut_8 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_9 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_10 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_11 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_12 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_13 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_14 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_15 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_16 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_17 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_18 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_19 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_20 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_21 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_22 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_23 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_24 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_25 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_26 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_27 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_28 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_29 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_30 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_31 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_32 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_33 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_34 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_35 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_36 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_37 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_38 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_39 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_40 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_41 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_42 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_43 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_44 | survived | 否 |
| solution.scoring_engine.x_aggregate_risk__mutmut_45 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_46 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_47 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_48 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_49 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_50 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_51 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_52 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_53 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_54 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_55 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_56 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_57 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_58 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_59 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_60 | killed | 是 |
| solution.scoring_engine.x_aggregate_risk__mutmut_61 | killed | 是 |
| solution.scoring_engine.x_insert_transaction__mutmut_1 | killed | 是 |
| solution.scoring_engine.x_insert_transaction__mutmut_2 | survived | 否 |
| solution.scoring_engine.x_insert_transaction__mutmut_3 | killed | 是 |
| solution.scoring_engine.x_insert_transaction__mutmut_4 | survived | 否 |
| solution.scoring_engine.x_insert_transaction__mutmut_5 | killed | 是 |
| solution.scoring_engine.x_insert_transaction__mutmut_6 | killed | 是 |
| solution.scoring_engine.x_insert_transaction__mutmut_7 | survived | 否 |
| solution.scoring_engine.x_insert_transaction__mutmut_8 | killed | 是 |
| solution.scoring_engine.x_insert_transaction__mutmut_9 | killed | 是 |
| solution.scoring_engine.x_insert_transaction__mutmut_10 | killed | 是 |
| solution.scoring_engine.x_insert_transaction__mutmut_11 | killed | 是 |
| solution.scoring_engine.x_insert_transaction__mutmut_12 | killed | 是 |
| solution.scoring_engine.x_insert_transaction__mutmut_13 | killed | 是 |
| solution.scoring_engine.x_insert_transaction__mutmut_14 | killed | 是 |
| solution.scoring_engine.x_insert_transaction__mutmut_15 | killed | 是 |
| solution.scoring_engine.x_insert_transaction__mutmut_16 | killed | 是 |
| solution.scoring_engine.x_insert_transaction__mutmut_17 | killed | 是 |
| solution.scoring_engine.x_insert_transaction__mutmut_18 | survived | 否 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_1 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_2 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_3 | survived | 否 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_4 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_5 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_6 | survived | 否 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_7 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_8 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_9 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_10 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_11 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_12 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_13 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_14 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_15 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_16 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_17 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_18 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_19 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_20 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_21 | survived | 否 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_22 | killed | 是 |
| solution.scoring_engine.x_check_concurrency_limit__mutmut_23 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_1 | survived | 否 |
| solution.scoring_engine.x_write_audit__mutmut_2 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_3 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_4 | survived | 否 |
| solution.scoring_engine.x_write_audit__mutmut_5 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_6 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_7 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_8 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_9 | survived | 否 |
| solution.scoring_engine.x_write_audit__mutmut_10 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_11 | survived | 否 |
| solution.scoring_engine.x_write_audit__mutmut_12 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_13 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_14 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_15 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_16 | survived | 否 |
| solution.scoring_engine.x_write_audit__mutmut_17 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_18 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_19 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_20 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_21 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_22 | survived | 否 |
| solution.scoring_engine.x_write_audit__mutmut_23 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_24 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_25 | survived | 否 |
| solution.scoring_engine.x_write_audit__mutmut_26 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_27 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_28 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_29 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_30 | survived | 否 |
| solution.scoring_engine.x_write_audit__mutmut_31 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_32 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_33 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_34 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_35 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_36 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_37 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_38 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_39 | killed | 是 |
| solution.scoring_engine.x_write_audit__mutmut_40 | killed | 是 |
| solution.scoring_engine.x_default_audit_version__mutmut_1 | killed | 是 |
| solution.scoring_engine.x_default_audit_version__mutmut_2 | killed | 是 |
| solution.scoring_engine.x_default_audit_version__mutmut_3 | killed | 是 |
| solution.scoring_engine.x_default_audit_version__mutmut_4 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_1 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_2 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_3 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_4 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_5 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_6 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_7 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_8 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_9 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_10 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_11 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_12 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_13 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_14 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_15 | survived | 否 |
| solution.scoring_engine.x_process_transaction__mutmut_16 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_17 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_18 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_19 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_20 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_21 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_22 | survived | 否 |
| solution.scoring_engine.x_process_transaction__mutmut_23 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_24 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_25 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_26 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_27 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_28 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_29 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_30 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_31 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_32 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_33 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_34 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_35 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_36 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_37 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_38 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_39 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_40 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_41 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_42 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_43 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_44 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_45 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_46 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_47 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_48 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_49 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_50 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_51 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_52 | killed | 是 |
| solution.scoring_engine.x_process_transaction__mutmut_53 | killed | 是 |

## 原始 `mutmut results --all true` 输出

```text
solution.scoring_engine.x__parse_timestamp__mutmut_1: survived
solution.scoring_engine.x__parse_timestamp__mutmut_2: killed
solution.scoring_engine.x__parse_timestamp__mutmut_3: killed
solution.scoring_engine.x__parse_timestamp__mutmut_4: survived
solution.scoring_engine.x__parse_timestamp__mutmut_5: killed
solution.scoring_engine.x__parse_timestamp__mutmut_6: survived
solution.scoring_engine.x__parse_timestamp__mutmut_7: killed
solution.scoring_engine.x__parse_timestamp__mutmut_8: killed
solution.scoring_engine.x__parse_timestamp__mutmut_9: killed
solution.scoring_engine.x__parse_timestamp__mutmut_10: killed
solution.scoring_engine.x__parse_timestamp__mutmut_11: killed
solution.scoring_engine.x__parse_timestamp__mutmut_12: killed
solution.scoring_engine.x__parse_timestamp__mutmut_13: killed
solution.scoring_engine.x__parse_timestamp__mutmut_14: killed
solution.scoring_engine.x__parse_timestamp__mutmut_15: killed
solution.scoring_engine.x__parse_timestamp__mutmut_16: survived
solution.scoring_engine.x__format_timestamp__mutmut_1: killed
solution.scoring_engine.x__format_timestamp__mutmut_2: killed
solution.scoring_engine.x__require_non_negative_int__mutmut_1: killed
solution.scoring_engine.x__require_non_negative_int__mutmut_2: killed
solution.scoring_engine.x__require_non_negative_int__mutmut_3: killed
solution.scoring_engine.x__require_non_negative_int__mutmut_4: killed
solution.scoring_engine.x__require_non_negative_int__mutmut_5: killed
solution.scoring_engine.x__require_non_negative_int__mutmut_6: survived
solution.scoring_engine.x_decision_for_score__mutmut_1: killed
solution.scoring_engine.x_decision_for_score__mutmut_2: killed
solution.scoring_engine.x_decision_for_score__mutmut_3: survived
solution.scoring_engine.x_decision_for_score__mutmut_4: killed
solution.scoring_engine.x_decision_for_score__mutmut_5: killed
solution.scoring_engine.x_decision_for_score__mutmut_6: killed
solution.scoring_engine.x_decision_for_score__mutmut_7: killed
solution.scoring_engine.x_decision_for_score__mutmut_8: survived
solution.scoring_engine.x_decision_for_score__mutmut_9: killed
solution.scoring_engine.x_decision_for_score__mutmut_10: killed
solution.scoring_engine.x_decision_for_score__mutmut_11: killed
solution.scoring_engine.x__load_active_rules__mutmut_1: killed
solution.scoring_engine.x__load_active_rules__mutmut_2: killed
solution.scoring_engine.x__load_active_rules__mutmut_3: killed
solution.scoring_engine.x__load_active_rules__mutmut_4: killed
solution.scoring_engine.x__load_active_rules__mutmut_5: killed
solution.scoring_engine.x__load_active_rules__mutmut_6: killed
solution.scoring_engine.x__load_active_rules__mutmut_7: killed
solution.scoring_engine.x_apply_rule__mutmut_1: killed
solution.scoring_engine.x_apply_rule__mutmut_2: killed
solution.scoring_engine.x_apply_rule__mutmut_3: survived
solution.scoring_engine.x_apply_rule__mutmut_4: killed
solution.scoring_engine.x_apply_rule__mutmut_5: killed
solution.scoring_engine.x_apply_rule__mutmut_6: killed
solution.scoring_engine.x_apply_rule__mutmut_7: killed
solution.scoring_engine.x_apply_rule__mutmut_8: killed
solution.scoring_engine.x_apply_rule__mutmut_9: killed
solution.scoring_engine.x_apply_rule__mutmut_10: killed
solution.scoring_engine.x_apply_rule__mutmut_11: killed
solution.scoring_engine.x_apply_rule__mutmut_12: killed
solution.scoring_engine.x_apply_rule__mutmut_13: killed
solution.scoring_engine.x_apply_rule__mutmut_14: killed
solution.scoring_engine.x_apply_rule__mutmut_15: killed
solution.scoring_engine.x_apply_rule__mutmut_16: killed
solution.scoring_engine.x_apply_rule__mutmut_17: killed
solution.scoring_engine.x_apply_rule__mutmut_18: killed
solution.scoring_engine.x_apply_rule__mutmut_19: killed
solution.scoring_engine.x_apply_rule__mutmut_20: killed
solution.scoring_engine.x_apply_rule__mutmut_21: killed
solution.scoring_engine.x_apply_rule__mutmut_22: killed
solution.scoring_engine.x_apply_rule__mutmut_23: killed
solution.scoring_engine.x_apply_rule__mutmut_24: killed
solution.scoring_engine.x_aggregate_risk__mutmut_1: killed
solution.scoring_engine.x_aggregate_risk__mutmut_2: survived
solution.scoring_engine.x_aggregate_risk__mutmut_3: killed
solution.scoring_engine.x_aggregate_risk__mutmut_4: killed
solution.scoring_engine.x_aggregate_risk__mutmut_5: killed
solution.scoring_engine.x_aggregate_risk__mutmut_6: killed
solution.scoring_engine.x_aggregate_risk__mutmut_7: survived
solution.scoring_engine.x_aggregate_risk__mutmut_8: killed
solution.scoring_engine.x_aggregate_risk__mutmut_9: killed
solution.scoring_engine.x_aggregate_risk__mutmut_10: killed
solution.scoring_engine.x_aggregate_risk__mutmut_11: killed
solution.scoring_engine.x_aggregate_risk__mutmut_12: killed
solution.scoring_engine.x_aggregate_risk__mutmut_13: killed
solution.scoring_engine.x_aggregate_risk__mutmut_14: killed
solution.scoring_engine.x_aggregate_risk__mutmut_15: killed
solution.scoring_engine.x_aggregate_risk__mutmut_16: killed
solution.scoring_engine.x_aggregate_risk__mutmut_17: killed
solution.scoring_engine.x_aggregate_risk__mutmut_18: killed
solution.scoring_engine.x_aggregate_risk__mutmut_19: killed
solution.scoring_engine.x_aggregate_risk__mutmut_20: killed
solution.scoring_engine.x_aggregate_risk__mutmut_21: killed
solution.scoring_engine.x_aggregate_risk__mutmut_22: killed
solution.scoring_engine.x_aggregate_risk__mutmut_23: killed
solution.scoring_engine.x_aggregate_risk__mutmut_24: killed
solution.scoring_engine.x_aggregate_risk__mutmut_25: killed
solution.scoring_engine.x_aggregate_risk__mutmut_26: killed
solution.scoring_engine.x_aggregate_risk__mutmut_27: killed
solution.scoring_engine.x_aggregate_risk__mutmut_28: killed
solution.scoring_engine.x_aggregate_risk__mutmut_29: killed
solution.scoring_engine.x_aggregate_risk__mutmut_30: killed
solution.scoring_engine.x_aggregate_risk__mutmut_31: killed
solution.scoring_engine.x_aggregate_risk__mutmut_32: killed
solution.scoring_engine.x_aggregate_risk__mutmut_33: killed
solution.scoring_engine.x_aggregate_risk__mutmut_34: killed
solution.scoring_engine.x_aggregate_risk__mutmut_35: killed
solution.scoring_engine.x_aggregate_risk__mutmut_36: killed
solution.scoring_engine.x_aggregate_risk__mutmut_37: killed
solution.scoring_engine.x_aggregate_risk__mutmut_38: killed
solution.scoring_engine.x_aggregate_risk__mutmut_39: killed
solution.scoring_engine.x_aggregate_risk__mutmut_40: killed
solution.scoring_engine.x_aggregate_risk__mutmut_41: killed
solution.scoring_engine.x_aggregate_risk__mutmut_42: killed
solution.scoring_engine.x_aggregate_risk__mutmut_43: killed
solution.scoring_engine.x_aggregate_risk__mutmut_44: survived
solution.scoring_engine.x_aggregate_risk__mutmut_45: killed
solution.scoring_engine.x_aggregate_risk__mutmut_46: killed
solution.scoring_engine.x_aggregate_risk__mutmut_47: killed
solution.scoring_engine.x_aggregate_risk__mutmut_48: killed
solution.scoring_engine.x_aggregate_risk__mutmut_49: killed
solution.scoring_engine.x_aggregate_risk__mutmut_50: killed
solution.scoring_engine.x_aggregate_risk__mutmut_51: killed
solution.scoring_engine.x_aggregate_risk__mutmut_52: killed
solution.scoring_engine.x_aggregate_risk__mutmut_53: killed
solution.scoring_engine.x_aggregate_risk__mutmut_54: killed
solution.scoring_engine.x_aggregate_risk__mutmut_55: killed
solution.scoring_engine.x_aggregate_risk__mutmut_56: killed
solution.scoring_engine.x_aggregate_risk__mutmut_57: killed
solution.scoring_engine.x_aggregate_risk__mutmut_58: killed
solution.scoring_engine.x_aggregate_risk__mutmut_59: killed
solution.scoring_engine.x_aggregate_risk__mutmut_60: killed
solution.scoring_engine.x_aggregate_risk__mutmut_61: killed
solution.scoring_engine.x_insert_transaction__mutmut_1: killed
solution.scoring_engine.x_insert_transaction__mutmut_2: survived
solution.scoring_engine.x_insert_transaction__mutmut_3: killed
solution.scoring_engine.x_insert_transaction__mutmut_4: survived
solution.scoring_engine.x_insert_transaction__mutmut_5: killed
solution.scoring_engine.x_insert_transaction__mutmut_6: killed
solution.scoring_engine.x_insert_transaction__mutmut_7: survived
solution.scoring_engine.x_insert_transaction__mutmut_8: killed
solution.scoring_engine.x_insert_transaction__mutmut_9: killed
solution.scoring_engine.x_insert_transaction__mutmut_10: killed
solution.scoring_engine.x_insert_transaction__mutmut_11: killed
solution.scoring_engine.x_insert_transaction__mutmut_12: killed
solution.scoring_engine.x_insert_transaction__mutmut_13: killed
solution.scoring_engine.x_insert_transaction__mutmut_14: killed
solution.scoring_engine.x_insert_transaction__mutmut_15: killed
solution.scoring_engine.x_insert_transaction__mutmut_16: killed
solution.scoring_engine.x_insert_transaction__mutmut_17: killed
solution.scoring_engine.x_insert_transaction__mutmut_18: survived
solution.scoring_engine.x_check_concurrency_limit__mutmut_1: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_2: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_3: survived
solution.scoring_engine.x_check_concurrency_limit__mutmut_4: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_5: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_6: survived
solution.scoring_engine.x_check_concurrency_limit__mutmut_7: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_8: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_9: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_10: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_11: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_12: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_13: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_14: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_15: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_16: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_17: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_18: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_19: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_20: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_21: survived
solution.scoring_engine.x_check_concurrency_limit__mutmut_22: killed
solution.scoring_engine.x_check_concurrency_limit__mutmut_23: killed
solution.scoring_engine.x_write_audit__mutmut_1: survived
solution.scoring_engine.x_write_audit__mutmut_2: killed
solution.scoring_engine.x_write_audit__mutmut_3: killed
solution.scoring_engine.x_write_audit__mutmut_4: survived
solution.scoring_engine.x_write_audit__mutmut_5: killed
solution.scoring_engine.x_write_audit__mutmut_6: killed
solution.scoring_engine.x_write_audit__mutmut_7: killed
solution.scoring_engine.x_write_audit__mutmut_8: killed
solution.scoring_engine.x_write_audit__mutmut_9: survived
solution.scoring_engine.x_write_audit__mutmut_10: killed
solution.scoring_engine.x_write_audit__mutmut_11: survived
solution.scoring_engine.x_write_audit__mutmut_12: killed
solution.scoring_engine.x_write_audit__mutmut_13: killed
solution.scoring_engine.x_write_audit__mutmut_14: killed
solution.scoring_engine.x_write_audit__mutmut_15: killed
solution.scoring_engine.x_write_audit__mutmut_16: survived
solution.scoring_engine.x_write_audit__mutmut_17: killed
solution.scoring_engine.x_write_audit__mutmut_18: killed
solution.scoring_engine.x_write_audit__mutmut_19: killed
solution.scoring_engine.x_write_audit__mutmut_20: killed
solution.scoring_engine.x_write_audit__mutmut_21: killed
solution.scoring_engine.x_write_audit__mutmut_22: survived
solution.scoring_engine.x_write_audit__mutmut_23: killed
solution.scoring_engine.x_write_audit__mutmut_24: killed
solution.scoring_engine.x_write_audit__mutmut_25: survived
solution.scoring_engine.x_write_audit__mutmut_26: killed
solution.scoring_engine.x_write_audit__mutmut_27: killed
solution.scoring_engine.x_write_audit__mutmut_28: killed
solution.scoring_engine.x_write_audit__mutmut_29: killed
solution.scoring_engine.x_write_audit__mutmut_30: survived
solution.scoring_engine.x_write_audit__mutmut_31: killed
solution.scoring_engine.x_write_audit__mutmut_32: killed
solution.scoring_engine.x_write_audit__mutmut_33: killed
solution.scoring_engine.x_write_audit__mutmut_34: killed
solution.scoring_engine.x_write_audit__mutmut_35: killed
solution.scoring_engine.x_write_audit__mutmut_36: killed
solution.scoring_engine.x_write_audit__mutmut_37: killed
solution.scoring_engine.x_write_audit__mutmut_38: killed
solution.scoring_engine.x_write_audit__mutmut_39: killed
solution.scoring_engine.x_write_audit__mutmut_40: killed
solution.scoring_engine.x_default_audit_version__mutmut_1: killed
solution.scoring_engine.x_default_audit_version__mutmut_2: killed
solution.scoring_engine.x_default_audit_version__mutmut_3: killed
solution.scoring_engine.x_default_audit_version__mutmut_4: killed
solution.scoring_engine.x_process_transaction__mutmut_1: killed
solution.scoring_engine.x_process_transaction__mutmut_2: killed
solution.scoring_engine.x_process_transaction__mutmut_3: killed
solution.scoring_engine.x_process_transaction__mutmut_4: killed
solution.scoring_engine.x_process_transaction__mutmut_5: killed
solution.scoring_engine.x_process_transaction__mutmut_6: killed
solution.scoring_engine.x_process_transaction__mutmut_7: killed
solution.scoring_engine.x_process_transaction__mutmut_8: killed
solution.scoring_engine.x_process_transaction__mutmut_9: killed
solution.scoring_engine.x_process_transaction__mutmut_10: killed
solution.scoring_engine.x_process_transaction__mutmut_11: killed
solution.scoring_engine.x_process_transaction__mutmut_12: killed
solution.scoring_engine.x_process_transaction__mutmut_13: killed
solution.scoring_engine.x_process_transaction__mutmut_14: killed
solution.scoring_engine.x_process_transaction__mutmut_15: survived
solution.scoring_engine.x_process_transaction__mutmut_16: killed
solution.scoring_engine.x_process_transaction__mutmut_17: killed
solution.scoring_engine.x_process_transaction__mutmut_18: killed
solution.scoring_engine.x_process_transaction__mutmut_19: killed
solution.scoring_engine.x_process_transaction__mutmut_20: killed
solution.scoring_engine.x_process_transaction__mutmut_21: killed
solution.scoring_engine.x_process_transaction__mutmut_22: survived
solution.scoring_engine.x_process_transaction__mutmut_23: killed
solution.scoring_engine.x_process_transaction__mutmut_24: killed
solution.scoring_engine.x_process_transaction__mutmut_25: killed
solution.scoring_engine.x_process_transaction__mutmut_26: killed
solution.scoring_engine.x_process_transaction__mutmut_27: killed
solution.scoring_engine.x_process_transaction__mutmut_28: killed
solution.scoring_engine.x_process_transaction__mutmut_29: killed
solution.scoring_engine.x_process_transaction__mutmut_30: killed
solution.scoring_engine.x_process_transaction__mutmut_31: killed
solution.scoring_engine.x_process_transaction__mutmut_32: killed
solution.scoring_engine.x_process_transaction__mutmut_33: killed
solution.scoring_engine.x_process_transaction__mutmut_34: killed
solution.scoring_engine.x_process_transaction__mutmut_35: killed
solution.scoring_engine.x_process_transaction__mutmut_36: killed
solution.scoring_engine.x_process_transaction__mutmut_37: killed
solution.scoring_engine.x_process_transaction__mutmut_38: killed
solution.scoring_engine.x_process_transaction__mutmut_39: killed
solution.scoring_engine.x_process_transaction__mutmut_40: killed
solution.scoring_engine.x_process_transaction__mutmut_41: killed
solution.scoring_engine.x_process_transaction__mutmut_42: killed
solution.scoring_engine.x_process_transaction__mutmut_43: killed
solution.scoring_engine.x_process_transaction__mutmut_44: killed
solution.scoring_engine.x_process_transaction__mutmut_45: killed
solution.scoring_engine.x_process_transaction__mutmut_46: killed
solution.scoring_engine.x_process_transaction__mutmut_47: killed
solution.scoring_engine.x_process_transaction__mutmut_48: killed
solution.scoring_engine.x_process_transaction__mutmut_49: killed
solution.scoring_engine.x_process_transaction__mutmut_50: killed
solution.scoring_engine.x_process_transaction__mutmut_51: killed
solution.scoring_engine.x_process_transaction__mutmut_52: killed
solution.scoring_engine.x_process_transaction__mutmut_53: killed
```
