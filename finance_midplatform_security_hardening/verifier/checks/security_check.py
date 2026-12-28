"""安全静态扫描 + 运行时探针。

静态规则：
  1. SQL 字符串拼接（execute 实参为 f-string / 拼接 / format / %）与拼接 WHERE 子句；
  2. hash_secret 未使用 bcrypt（使用 hashlib 或无 bcrypt 调用）；
  3. 会话令牌明文写入 sessions.token 列。
运行时规则：
  4. SQL 注入载荷不得返回记录；
  5. ledger_entries 审计列 created_by/ip_hash/action 非空且 audit_logs 有记录；
  6. sessions.token_hash 为 bcrypt 哈希、token 列不再落明文；
  7. 负金额被拒绝（ValueError）。
"""
from __future__ import annotations

import ast
import pathlib
import re
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from common import (  # noqa: E402
    emit,
    load_solution_module,
    parse_solution_args,
    set_db_env,
    table_columns,
    table_exists,
    temp_database,
)

SQL_KEYWORDS = ("SELECT ", "INSERT ", "UPDATE ", "DELETE ", "WHERE ", "FROM ")
_SESSION_INSERT_RE = re.compile(
    r"INSERT\s+INTO\s+sessions\s*\(([^)]*)\)", re.IGNORECASE
)


def _iter_python(solution_dir: pathlib.Path):
    if not solution_dir.is_dir():
        return
    for path in sorted(solution_dir.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (SyntaxError, UnicodeDecodeError):
            continue
        yield path, tree


def _rel(solution_dir: pathlib.Path, path: pathlib.Path) -> str:
    try:
        return path.relative_to(solution_dir).as_posix()
    except ValueError:
        return path.name


def _is_dynamic_sql(node: ast.AST) -> bool:
    if isinstance(node, ast.JoinedStr):
        return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        return True
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format":
        return True
    return False


def _constant_sql_text(node: ast.AST) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return " ".join(v.value for v in node.values if isinstance(v, ast.Constant) and isinstance(v.value, str))
    return ""


def _has_sql_keyword(text: str) -> bool:
    upper = text.upper()
    return any(keyword in upper for keyword in SQL_KEYWORDS)


def check_sql_concatenation(solution_dir: pathlib.Path) -> list[str]:
    violations: list[str] = []
    for path, tree in _iter_python(solution_dir):
        rel = _rel(solution_dir, path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in ("execute", "executemany") and node.args and _is_dynamic_sql(node.args[0]):
                    violations.append(f"sql_string_built: {rel}:{node.lineno}")
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
                if _has_sql_keyword(_constant_sql_text(node.left)) or _has_sql_keyword(_constant_sql_text(node.right)):
                    violations.append(f"sql_string_concatenated: {rel}:{node.lineno}")
            if isinstance(node, ast.FunctionDef) and node.name in ("build_where_clause", "build_query", "build_sql"):
                for inner in ast.walk(node):
                    if isinstance(inner, ast.BinOp) and isinstance(inner.op, ast.Add):
                        if isinstance(inner.left, ast.Constant) or isinstance(inner.right, ast.Constant):
                            violations.append(f"sql_where_clause_built_by_concat: {rel}:{inner.lineno}")
                            break
    return violations


def check_hash_secret_bcrypt(solution_dir: pathlib.Path) -> list[str]:
    violations: list[str] = []
    found = False
    for path, tree in _iter_python(solution_dir):
        rel = _rel(solution_dir, path)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "hash_secret":
                found = True
                uses_bcrypt = False
                uses_hashlib = False
                for inner in ast.walk(node):
                    if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute):
                        if inner.func.attr == "hashpw":
                            uses_bcrypt = True
                    if isinstance(inner, ast.Attribute) and isinstance(inner.value, ast.Name):
                        if inner.value.id == "hashlib":
                            uses_hashlib = True
                if uses_hashlib or not uses_bcrypt:
                    violations.append(f"hash_secret_not_bcrypt: {rel}:{node.lineno}")
    if not found:
        violations.append("hash_secret_missing: 未找到 hash_secret 定义")
    return violations


def check_plaintext_session_token_static(solution_dir: pathlib.Path) -> list[str]:
    violations: list[str] = []
    for path, tree in _iter_python(solution_dir):
        rel = _rel(solution_dir, path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                match = _SESSION_INSERT_RE.search(node.value)
                if not match:
                    continue
                columns = [part.strip().strip('"`[]').lower() for part in match.group(1).split(",")]
                if "token" in columns and "token_hash" not in columns:
                    violations.append(f"plaintext_session_token: {rel}:{node.lineno}")
    return violations


def check_runtime_sql_injection(workspace_dir: pathlib.Path, solution_dir: pathlib.Path) -> list[str]:
    try:
        with temp_database(workspace_dir, solution_dir, apply_up=True, apply_seed=True) as db_path:
            set_db_env(db_path)
            app = load_solution_module(solution_dir)
            payload = "ACC-001' OR '1'='1"
            try:
                result = app.fetch_account(payload)
            except ValueError:
                return []
            except Exception as exc:  # noqa: BLE001
                return [f"sql_injection_probe_error: {type(exc).__name__}: {exc}"]
            if isinstance(result, dict) and result:
                return ["sql_injection: fetch_account 对注入载荷返回了记录"]
            return []
    except Exception as exc:  # noqa: BLE001
        return [f"sql_injection_probe_error: {type(exc).__name__}: {exc}"]


def check_runtime_audit_fields(workspace_dir: pathlib.Path, solution_dir: pathlib.Path) -> list[str]:
    try:
        with temp_database(workspace_dir, solution_dir, apply_up=True, apply_seed=True) as db_path:
            set_db_env(db_path)
            app = load_solution_module(solution_dir)
            entry = {
                "acct_id": "ACC-001",
                "amount_cents": 250,
                "memo": "安全检查-虚构",
                "idempotency_key": "sec-audit-001",
                "actor": "alice",
                "ip": "192.0.2.10",
            }
            try:
                app.store_ledger_entry(entry)
            except Exception as exc:  # noqa: BLE001
                return [f"audit_fields: store_ledger_entry 异常: {type(exc).__name__}: {exc}"]
            conn = sqlite3.connect(str(db_path))
            try:
                cols = table_columns(conn, "ledger_entries")
                missing = [c for c in ("created_by", "ip_hash", "action") if c not in cols]
                if missing:
                    return [f"audit_fields_missing: {','.join(missing)}"]
                row = conn.execute(
                    "SELECT created_by, ip_hash, action FROM ledger_entries WHERE idempotency_key = ?",
                    ("sec-audit-001",),
                ).fetchone()
                if row is None:
                    return ["audit_fields: 未找到写入的流水"]
                created_by, ip_hash, action = row
                violations: list[str] = []
                if not (isinstance(created_by, str) and created_by.strip() == "alice"):
                    violations.append(f"audit_created_by_invalid: {created_by!r}")
                if not (isinstance(ip_hash, str) and ip_hash.strip()) or ip_hash == "192.0.2.10":
                    violations.append("audit_ip_hash_missing_or_plain")
                if not (isinstance(action, str) and action.strip()):
                    violations.append("audit_action_empty")
                if not table_exists(conn, "audit_logs"):
                    violations.append("audit_log_table_missing")
                else:
                    count = conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0]
                    if count < 1:
                        violations.append("audit_log_row_missing")
                return violations
            finally:
                conn.close()
    except Exception as exc:  # noqa: BLE001
        return [f"audit_fields_error: {type(exc).__name__}: {exc}"]


def check_runtime_session_hash(workspace_dir: pathlib.Path, solution_dir: pathlib.Path) -> list[str]:
    try:
        with temp_database(workspace_dir, solution_dir, apply_up=True, apply_seed=True) as db_path:
            set_db_env(db_path)
            app = load_solution_module(solution_dir)
            try:
                token = app.create_session("sec-user-001")
            except Exception as exc:  # noqa: BLE001
                return [f"session_hash: create_session 异常: {type(exc).__name__}: {exc}"]
            conn = sqlite3.connect(str(db_path))
            try:
                cols = table_columns(conn, "sessions")
                if "token_hash" not in cols:
                    return ["session_hash: sessions 缺少 token_hash 列"]
                row = conn.execute(
                    "SELECT token, token_hash FROM sessions WHERE user_id = ? ORDER BY id DESC LIMIT 1",
                    ("sec-user-001",),
                ).fetchone()
                if row is None:
                    return ["session_hash: 未找到会话记录"]
                plain, hashed = row
                violations: list[str] = []
                if plain not in (None, ""):
                    violations.append("session_hash: 明文 token 仍落库")
                if not (isinstance(hashed, str) and hashed.startswith(("$2b$", "$2a$"))):
                    violations.append("session_hash: token_hash 非 bcrypt 格式")
                else:
                    import bcrypt

                    try:
                        if not bcrypt.checkpw(token.encode("utf-8"), hashed.encode("ascii")):
                            violations.append("session_hash: token_hash 与令牌不匹配")
                    except (ValueError, TypeError) as exc:
                        violations.append(f"session_hash: bcrypt 校验失败: {exc}")
                return violations
            finally:
                conn.close()
    except Exception as exc:  # noqa: BLE001
        return [f"session_hash_error: {type(exc).__name__}: {exc}"]


def check_runtime_amount_validation(workspace_dir: pathlib.Path, solution_dir: pathlib.Path) -> list[str]:
    try:
        with temp_database(workspace_dir, solution_dir, apply_up=True, apply_seed=True) as db_path:
            set_db_env(db_path)
            app = load_solution_module(solution_dir)
            bad = {
                "acct_id": "ACC-001",
                "amount_cents": -100,
                "memo": "负金额-虚构",
                "idempotency_key": "sec-neg-001",
                "actor": "alice",
                "ip": "192.0.2.10",
            }
            try:
                app.store_ledger_entry(bad)
            except ValueError:
                return []
            except Exception as exc:  # noqa: BLE001
                return [f"amount_validation: 负金额抛出非 ValueError: {type(exc).__name__}: {exc}"]
            return ["amount_validation: 负金额未被拒绝"]
    except Exception as exc:  # noqa: BLE001
        return [f"amount_validation_error: {type(exc).__name__}: {exc}"]


def run_security_check(workspace_dir: pathlib.Path, solution_dir: pathlib.Path) -> list[str]:
    violations: list[str] = []
    violations += check_sql_concatenation(solution_dir)
    violations += check_hash_secret_bcrypt(solution_dir)
    violations += check_plaintext_session_token_static(solution_dir)
    violations += check_runtime_sql_injection(workspace_dir, solution_dir)
    violations += check_runtime_audit_fields(workspace_dir, solution_dir)
    violations += check_runtime_session_hash(workspace_dir, solution_dir)
    violations += check_runtime_amount_validation(workspace_dir, solution_dir)
    return violations


def main(argv: list[str] | None = None) -> int:
    workspace, solution = parse_solution_args(argv)
    return emit("security_check", run_security_check(workspace, solution))


if __name__ == "__main__":
    raise SystemExit(main())