"""事务、行锁与幂等控制公共工具。

- 所有事务统一设置 lock_timeout（来自 config.Settings，可经环境变量覆盖）。
- 行锁统一按主键排序后 SELECT ... FOR UPDATE，避免交叉加锁导致死锁。
- 死锁/序列化失败自动重试；锁等待超时抛出 LockTimeoutError。
- 重复结算抛出 DuplicateSettlementError（由数据库唯一约束兜底）。
"""

from __future__ import annotations

from typing import Callable, Iterable, TypeVar

import psycopg2
import psycopg2.errors

from config import Settings, load_settings

T = TypeVar("T")


class DuplicateSettlementError(Exception):
    """重复结算请求：同一清分记录或同一幂等键已被结算。"""


class LockTimeoutError(Exception):
    """行锁等待超过 TXN_LOCK_TIMEOUT_MS。"""


def connect(settings: Settings | None = None) -> psycopg2.extensions.connection:
    """建立一条非自动提交连接；连接串只来自 Settings。"""
    settings = settings or load_settings()
    conn = psycopg2.connect(settings.database_url)
    conn.autocommit = False
    return conn


def _apply_txn_settings(cur, settings: Settings) -> None:
    # set_config(..., is_local=true) 等价于 SET LOCAL，只作用于当前事务。
    cur.execute(
        "SELECT set_config('lock_timeout', %s, true)",
        (f"{settings.txn_lock_timeout_ms}ms",),
    )


def lock_accounts(cur, account_ids: Iterable[str]) -> list[tuple[str, int]]:
    """按 account_id 升序锁定账户行，返回 (account_id, balance_cents)。"""
    ordered = sorted(set(account_ids))
    if not ordered:
        return []
    cur.execute(
        """
        SELECT account_id, balance_cents
        FROM accounts
        WHERE account_id = ANY(%s)
        ORDER BY account_id
        FOR UPDATE
        """,
        (ordered,),
    )
    rows = cur.fetchall()
    if len(rows) != len(ordered):
        found = {row[0] for row in rows}
        missing = sorted(set(ordered) - found)
        raise LookupError(f"unknown account_id: {missing}")
    return [(row[0], int(row[1])) for row in rows]


def run_in_transaction(
    fn: Callable[[psycopg2.extensions.cursor], T],
    settings: Settings | None = None,
) -> T:
    """在受控事务中执行 fn(cur)；死锁/序列化失败按配置重试。"""
    settings = settings or load_settings()
    last_exc: Exception | None = None
    for _attempt in range(settings.txn_max_retries):
        conn = connect(settings)
        try:
            with conn:
                with conn.cursor() as cur:
                    _apply_txn_settings(cur, settings)
                    return fn(cur)
        except psycopg2.errors.LockNotAvailable as exc:
            raise LockTimeoutError(
                f"row lock wait exceeded {settings.txn_lock_timeout_ms}ms"
            ) from exc
        except (
            psycopg2.errors.DeadlockDetected,
            psycopg2.errors.SerializationFailure,
        ) as exc:
            last_exc = exc
        finally:
            conn.close()
    if last_exc is not None:
        raise last_exc
    raise RuntimeError("transaction failed without a captured exception")
