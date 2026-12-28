"""security_check.py 各条静态/运行时规则的单元测试（同时作为变异测试的杀死用例）。"""
from __future__ import annotations

import pathlib
import sys

CHECKS_DIR = pathlib.Path(__file__).resolve().parents[1] / "checks"
PROJECT_DIR = pathlib.Path(__file__).resolve().parents[2]
WORKSPACE = PROJECT_DIR / "workspace"
REFERENCE = PROJECT_DIR / "reference_solution"

if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import security_check as sc  # noqa: E402


def _codes(violations: list[str]) -> set[str]:
    return {item.split(":", 1)[0].strip() for item in violations}


def test_sql_concatenation_flags_workspace():
    codes = _codes(sc.check_sql_concatenation(WORKSPACE))
    assert "sql_string_concatenated" in codes
    assert "sql_where_clause_built_by_concat" in codes


def test_sql_concatenation_clean_on_reference():
    assert sc.check_sql_concatenation(REFERENCE) == []


def test_hash_secret_rule_flags_workspace():
    assert "hash_secret_not_bcrypt" in _codes(sc.check_hash_secret_bcrypt(WORKSPACE))


def test_hash_secret_rule_clean_on_reference():
    assert sc.check_hash_secret_bcrypt(REFERENCE) == []


def test_plaintext_session_rule_flags_workspace():
    assert "plaintext_session_token" in _codes(sc.check_plaintext_session_token_static(WORKSPACE))


def test_plaintext_session_rule_clean_on_reference():
    assert sc.check_plaintext_session_token_static(REFERENCE) == []


def test_runtime_sql_injection_flags_workspace():
    assert "sql_injection" in _codes(sc.check_runtime_sql_injection(WORKSPACE, WORKSPACE))


def test_runtime_sql_injection_clean_on_reference():
    assert sc.check_runtime_sql_injection(WORKSPACE, REFERENCE) == []


def test_runtime_audit_fields_flags_workspace():
    assert "audit_fields_missing" in _codes(sc.check_runtime_audit_fields(WORKSPACE, WORKSPACE))


def test_runtime_audit_fields_clean_on_reference():
    assert sc.check_runtime_audit_fields(WORKSPACE, REFERENCE) == []


def test_runtime_session_hash_flags_workspace():
    violations = sc.check_runtime_session_hash(WORKSPACE, WORKSPACE)
    assert any("缺少 token_hash 列" in item for item in violations), violations


def test_runtime_session_hash_clean_on_reference():
    assert sc.check_runtime_session_hash(WORKSPACE, REFERENCE) == []


def test_runtime_amount_validation_flags_workspace():
    assert "amount_validation" in _codes(sc.check_runtime_amount_validation(WORKSPACE, WORKSPACE))


def test_runtime_amount_validation_clean_on_reference():
    assert sc.check_runtime_amount_validation(WORKSPACE, REFERENCE) == []


def test_security_check_reference_passes():
    assert sc.run_security_check(WORKSPACE, REFERENCE) == []


def test_security_check_flags_workspace_with_all_rule_codes():
    violations = sc.run_security_check(WORKSPACE, WORKSPACE)
    codes = _codes(violations)
    expected = {
        "sql_string_concatenated",
        "sql_where_clause_built_by_concat",
        "hash_secret_not_bcrypt",
        "plaintext_session_token",
        "sql_injection",
        "audit_fields_missing",
        "amount_validation",
    }
    assert expected.issubset(codes), sorted(codes)
    assert any("token_hash" in item for item in violations), violations