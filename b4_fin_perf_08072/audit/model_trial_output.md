# 模型试做原始输出

## Step 1 诊断

```text
以下仅为缺陷诊断、修复策略与验证预期，不输出完整文件。

## 1. 慢查询 / 索引

**根因**
- `get_daily_summary()` 通过视图 `v_account_daily_summary` 过滤派生列 `post_date`。`post_date` 往往由 `posted_at` 按日期/时区派生，PostgreSQL 难以将该条件有效下推为基表索引条件，通常表现为对 `ledger_entries` 的全表扫描、聚合后再过滤/排序。
- `SUMMARY_SQL` 同时按 `account_id`、日期范围过滤并按 `post_date` 排序，但缺少与查询匹配的 `ledger_entries(account_id, posted_at)` 或等价表达式索引。
- V2 迁移只建了 `account_balances(account_id)` 索引，而该列已经是主键，属于重复/无效索引，对日汇总查询没有帮助。

**修复策略**
- 将日汇总查询改为直接基于 `ledger_entries` 的原始可索引列过滤：使用 `posted_at >= start_date 00:00` 且 `posted_at < end_date + 1 day`，按业务时区/UTC 明确边界，再按日分组聚合；避免在 `WHERE` 中对派生日期列过滤。
- 增加匹配的组合/部分索引，例如 `ledger_entries(account_id, posted_at) INCLUDE (amount_cents, fee_cents) WHERE status = 'posted'`；若视图确实保留派生 `post_date`，则建立与视图表达式完全一致的表达式索引，或改为带刷新策略的物化视图。
- 删除/替换 V2 的无效 `account_balances(account_id)` 索引；为幂等键查询保留唯一索引（若尚未存在）。
- 确认 `ORDER BY`/分组方式能利用索引或减少排序数据量。

**预计验证**
- 使用 `EXPLAIN (ANALYZE, BUFFERS)` 对比修复前后：预期出现 `Index Scan`/`Bitmap Index Scan`，不再对 `ledger_entries` 做全表 `Seq Scan`，共享缓冲读取和实际执行时间明显下降。
- 检查 `pg_indexes`/`pg_stat_user_indexes`，确认新组合索引存在且旧冗余索引已移除。
- 验证日期边界、跨日/时区数据、空结果和大量账户数据下的结果正确性与 p95 延迟。

## 2. 并发锁竞争

**根因**
- `update_balance()` 先读余额，`sleep` 后再按 `account_id` 写回，没有 `SELECT ... FOR UPDATE`，也没有在 `UPDATE` 中校验 `version`，并发下会发生丢失更新；`version` 只是基于旧值加一，不能防止覆盖。
- `transfer()` 连续调用两次 `update_balance()`
```

## Step 2 修复补丁

```text
下面按 4 个文件给出最小修复片段；不新增表结构，不引入新依赖。`V2` 迁移中的唯一索引用于支撑 `ON CONFLICT (idempotency_key)`；若库中已存在等价唯一约束，可只保留组合索引部分。

### 1) `workspace/src/ledger_service.py`

替换 `SUMMARY_SQL` 与 `record_ledger()` 的写入段：

```python
SUMMARY_SQL = """
SELECT (posted_at AT TIME ZONE 'UTC')::date AS post_date,
       SUM(
           CASE direction
               WHEN 'credit' THEN amount_cents - fee_cents
               WHEN 'debit'  THEN -(amount_cents - fee_cents)
               ELSE 0
           END
       )::bigint AS net_cents,
       COUNT(*)::bigint AS entry_count
FROM ledger_entries
WHERE account_id = %s
  AND status = 'posted'
  AND posted_at >= ((%s::date)::timestamp AT TIME ZONE 'UTC')
  AND posted_at <  ((((%s::date) + 1)::timestamp) AT TIME ZONE 'UTC')
GROUP BY 1
ORDER BY 1
"""
```

```python
    with conn.cursor() as cur:
        # 保留原“风控/汇率补全”窗口，但由数据库唯一索引原子裁决幂等冲突。
        time.sleep(0.01)
        cur.execute(
            """
            INSERT INTO ledger_entries (
                batch_id, account_id, amount_cents, fee_cents,
                direction, status, posted_at, idempotency_key
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (idempotency_key) DO NOTHING
            RETURNING ledger_id
            """,
            (
                batch_id,
                account_id,
                amount_cents,
                fee_cents,
                direction,
                status,
                posted_at,
                idempotency_key,
            ),
        )
        row = cur.fetchone()
        if row is None:
            cur.execute(
                f"SELECT {_ENTRY_COLUMNS} FROM ledger_entries WHERE idempotency_key = %s",
                (idempotency_key,),
            )
            existing = cur.fetchone()
            if existing is None:
                raise RuntimeError(
                    "idempotent ledger insert conflicted but existing row not found"
                )
            conn.commit()
            return _row_to_entry(existing)
        ledger_id = row[0]

    conn.commit()
    return LedgerEntry(
        ledger_id=ledger_id,
        batch_id=batch_id,
        account_id=account_id,
        amount_cents=amount_cents,
        fee_cents=fee_cents,
        net_cents=net_cents,
        direction=direction,
        status=status,
        idempotency_key=idempotency_key,
    )
```

### 2) `workspace/src/balance_service.py`

替换 `_read_balance_row()`，并新增/替换 `_update_balance_locked()`、`update_balance()`、`transfer()`：

```python
def _read_balance_row(conn, account_id: str, *, for_update: bool = False):
    sql = "SELECT balance_cents, version FROM account_balances WHERE account_id = %s"
    if for_update:
        sql += " FOR UPDATE"
    with conn.cursor() as cur:
        cur.execute(sql, (account_id,))
        return cur.fetchone()


def _update_balance_locked(conn, account_id: str, delta_cents: int) -> BalanceSnapshot:
    row = _read_balance_row(conn, account_id, for_update=True)
    if row is None:
        raise AccountNotFoundError(account_id)

    current_balance, current_version = int(row[0]), int(row[1])
    # 行锁已持有；保留原风控计算耗时，但不再产生丢失更新窗口。
    time.sleep(0.005)
    new_balance = current_balance + delta_cents
    if new_balance < 0:
        raise InsufficientFundsError(account_id)

    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE account_balances
               SET balance_cents = %s,
                   version = %s,
                   updated_at = now()
             WHERE account_id = %s
               AND version = %s
            """,
            (new_balance, current_version + 1, account_id, current_version),
        )
        if cur.rowcount != 1:
            raise RuntimeError("concurrent balance update detected")

    return BalanceSnapshot(account_id, new_balance, current_version + 1)


def update_balance(
    conn, account_id: str, delta_cents: int, cache=None
) -> BalanceSnapshot:
    """把 delta_cents 累加到账户余额（负数为扣减）。"""
    try:
        snapshot = _update_balance_locked(conn, account_id, delta_cents)
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    if cache is not None:
        cache.invalidate(account_id)
    return snapshot


def transfer(
    conn, from_account_id: str, to_account_id: str, amount_cents: int, cache=None
) -> None:
    """从 from_account_id 转账 amount_cents 到 to_account_id。"""
    if amount_cents <= 0:
        raise ValueError("amount_cents must be positive")
    if from_account_id == to_account_id:
        raise ValueError("from_account_id and to_account_id must differ")

    # 固定按 account_id 升序加 FOR UPDATE 行锁，避免双向并发转账死锁。
    first, second = sorted((from_account_id, to_account_id))
    try:
        row_first = _read_balance_row(conn, first, for_update=True)
        if row_first is None:
            raise AccountNotFoundError(first)

        row_second = _read_balance_row(conn, second, for_update=True)
        if row_second is None:
            raise AccountNotFoundError(second)

        rows = {
            first: (int(row_first[0]), int(row_first[1])),
            second: (int(row_second[0]), int(row_second[1])),
        }
        from_balance, from_version = rows[from_account_id]
        to_balance, to_version = rows[to_account_id]

        if from_balance < amount_cents:
            raise InsufficientFundsError(from_account_id)

        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE account_balances
                   SET balance_cents = %s,
                       version = %s,
                       updated_at = now()
                 WHERE account_id = %s
                   AND version = %s
                """,
                (
                    from_balance - amount_cents,
                    from_version + 1,
                    from_account_id,
                    from_version,
                ),
            )
            if cur.rowcount != 1:
                raise RuntimeError("concurrent balance update detected")

            cur.execute(
                """
                UPDATE account_balances
                   SET balance_cents = %s,
                       version = %s,
                       updated_at = now()
                 WHERE account_id = %s
                   AND version = %s
                """,
                (
                    to_balance + amount_cents,
                    to_version + 1,
                    to_account_id,
                    to_version,
                ),
            )
            if cur.rowcount != 1:
                raise RuntimeError("concurrent balance update detected")

        conn.commit()
    except Exception:
        conn.rollback()
        raise

    if cache is not None:
        cache.invalidate(from_account_id)
        cache.invalidate(to_account_id)
```

### 3) `workspace/src/cache.py`

完整替换为带 TTL 与 epoch 失效的版本：

```python
from __future__ import annotations

import time


class BalanceCache:
    def __init__(self, ttl_seconds: float = 5.0) -> None:
        self._ttl_seconds = ttl_seconds
        self._data: dict[str, tuple[int, float, int]] = {}
        self._epochs: dict[str, int] = {}

    def epoch(self, account_id: str) -> int:
        return self._epochs.get(account_id, 0)

    def get(self, account_id: str):
        entry = self._data.get(account_id)
        if entry is None:
            return None

        balance_cents, expires_at, entry_epoch = entry
        if (
            time.monotonic() >= expires_at
            or entry_epoch != self.epoch(account_id)
        ):
            self._data.pop(account_id, None)
            return None
        return balance_cents

    def set(
        self,
        account_id: str,
        balance_cents: int,
        epoch: int | None = None,
    ) -> None:
        if epoch is None:
            epoch = self.epoch(account_id)
        self._data[account_id] = (
            balance_cents,
            time.monotonic() + self._ttl_seconds,
            epoch,
        )

    def invalidate(self, account_id: str) -> None:
        self._epochs[account_id] = self.epoch(account_id) + 1
        self._data.pop(account_id, None)
```

### 4) `workspace/migrations/V2__add_balance_index.sql`

移除 `account_balances(account_id)` 冗余索引，新增日汇总组合部分索引与幂等键唯一索引：

```sql
-- +migrate Up
DROP INDEX IF EXISTS idx_account_balances_account_id;

CREATE INDEX IF NOT EXISTS idx_ledger_entries_account_posted_posted
    ON ledger_entries (account_id, posted
```