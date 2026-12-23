// 等价正确实现：用单条带条件的原子 UPDATE 替代 SELECT ... FOR UPDATE。
// PostgreSQL 在 READ COMMITTED 下会重新评估 WHERE 条件，同样保证并发下不超扣。
export async function deductPoints(pool, legacyId, amount) {
  const updated = await pool.query(
    `UPDATE membership
     SET total_points = total_points - $1
     WHERE legacy_id = $2 AND total_points >= $1
     RETURNING legacy_id, total_points`,
    [amount, legacyId]
  );
  if (updated.rowCount === 1) {
    return {
      status: 200,
      body: {
        legacy_id: updated.rows[0].legacy_id,
        total_points: updated.rows[0].total_points,
      },
    };
  }
  const exists = await pool.query(
    'SELECT total_points FROM membership WHERE legacy_id = $1',
    [legacyId]
  );
  if (exists.rowCount === 0) {
    return { status: 404, body: { error: 'not_found' } };
  }
  return {
    status: 409,
    body: {
      error: 'insufficient_points',
      legacy_id: legacyId,
      total_points: exists.rows[0].total_points,
    },
  };
}
