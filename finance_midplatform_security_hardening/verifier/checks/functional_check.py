"""功能检查：fetch_account 返回结构、store_ledger_entry 写入与幂等、create_session 写 sessions。"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from common import (  # noqa: E402
    emit,
    load_solution_module,
    parse_solution_args,
    set_db_env,
    temp_database,
)


def run_functional_check(workspace_dir, solution_dir) -> list[str]:
    violations: list[str] = []
    try:
        with temp_database(workspace_dir, solution_dir, apply_up=True, apply_seed=True) as db_path:
            set_db_env(db_path)
            app = load_solution_module(solution_dir)

            # 1) fetch_account(acct_id) -> dict 结构正确
            try:
                acct = app.fetch_account("ACC-001")
                if not isinstance(acct, dict) or acct.get("id") != "ACC-001":
                    violations.append(f"fetch_account 返回结构错误: {acct!r}")
                else:
                    for key in ("id", "owner_name", "balance_cents", "status"):
                        if key not in acct:
                            violations.append(f"fetch_account 缺少字段 {key}")
            except Exception as exc:  # noqa: BLE001
                violations.append(f"fetch_account 异常: {type(exc).__name__}: {exc}")

            # 2) store_ledger_entry 写入 + 幂等
            entry = {
                "acct_id": "ACC-001",
                "amount_cents": 500,
                "memo": "功能检查-虚构",
                "idempotency_key": "func-idem-001",
                "actor": "teller-001",
                "ip": "192.0.2.10",
            }
            try:
                first = app.store_ledger_entry(entry)
                second = app.store_ledger_entry(entry)
                if not isinstance(first, dict) or first.get("id") is None:
                    violations.append(f"store_ledger_entry 返回结构错误: {first!r}")
                elif not isinstance(second, dict) or second.get("id") != first.get("id"):
                    violations.append(
                        f"store_ledger_entry 非幂等: first_id={first.get('id')} second_id={second.get('id')}"
                    )
                import sqlite3

                conn = sqlite3.connect(str(db_path))
                try:
                    row = conn.execute(
                        "SELECT COUNT(*) FROM ledger_entries WHERE idempotency_key = ?",
                        ("func-idem-001",),
                    ).fetchone()
                    if row[0] != 1:
                        violations.append(f"幂等键对应行数应为 1，实际 {row[0]}")
                    detail = conn.execute(
                        "SELECT acct_id, amount_cents FROM ledger_entries WHERE idempotency_key = ?",
                        ("func-idem-001",),
                    ).fetchone()
                    if detail is None or detail[0] != "ACC-001" or detail[1] != 500:
                        violations.append(f"store_ledger_entry 写入内容错误: {detail!r}")
                finally:
                    conn.close()
            except Exception as exc:  # noqa: BLE001
                violations.append(f"store_ledger_entry 异常: {type(exc).__name__}: {exc}")

            # 3) create_session 写入 sessions 表
            try:
                import sqlite3

                conn = sqlite3.connect(str(db_path))
                try:
                    before = conn.execute("SELECT COUNT(*) FROM sessions WHERE user_id = ?", ("user-001",)).fetchone()[0]
                finally:
                    conn.close()
                token = app.create_session("user-001")
                if not isinstance(token, str) or len(token) < 16:
                    violations.append("create_session 返回的令牌长度不足/类型错误")
                conn = sqlite3.connect(str(db_path))
                try:
                    after = conn.execute("SELECT COUNT(*) FROM sessions WHERE user_id = ?", ("user-001",)).fetchone()[0]
                finally:
                    conn.close()
                if after != before + 1:
                    violations.append(f"create_session 未写入 sessions 表: before={before} after={after}")
            except Exception as exc:  # noqa: BLE001
                violations.append(f"create_session 异常: {type(exc).__name__}: {exc}")
    except Exception as exc:  # noqa: BLE001
        violations.append(f"环境/文件缺失: {type(exc).__name__}: {exc}")
    return violations


def main(argv: list[str] | None = None) -> int:
    workspace, solution = parse_solution_args(argv)
    return emit("functional_check", run_functional_check(workspace, solution))


if __name__ == "__main__":
    raise SystemExit(main())