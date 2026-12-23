// 并发扣减：事务内 SELECT ... FOR UPDATE 锁住单个会员行，
// 余额不足回滚并返回 409；成功返回扣减后的积分。
export async function deductPoints(pool, legacyId, amount) {
  const client = await pool.connect();
  try {
    await client.query('BEGIN');
    const locked = await client.query(
      'SELECT legacy_id, total_points FROM membership WHERE legacy_id = $1 FOR UPDATE',
      [legacyId]
    );
    if (locked.rowCount === 0) {
      await client.query('ROLLBACK');
      return { status: 404, body: { error: 'not_found' } };
    }
    const current = locked.rows[0].total_points;
    if (current < amount) {
      await client.query('ROLLBACK');
      return {
        status: 409,
        body: {
          error: 'insufficient_points',
          legacy_id: legacyId,
          total_points: current,
        },
      };
    }
    const updated = await client.query(
      `UPDATE membership
       SET total_points = total_points - $1
       WHERE legacy_id = $2
       RETURNING legacy_id, total_points`,
      [amount, legacyId]
    );
    await client.query('COMMIT');
    return {
      status: 200,
      body: {
        legacy_id: updated.rows[0].legacy_id,
        total_points: updated.rows[0].total_points,
      },
    };
  } catch (err) {
    try {
      await client.query('ROLLBACK');
    } catch {
      // ignore rollback errors; original error is rethrown below
    }
    throw err;
  } finally {
    client.release();
  }
}
