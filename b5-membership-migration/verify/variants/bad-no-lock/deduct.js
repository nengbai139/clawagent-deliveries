// 错误实现：先读后写没有行锁（存在丢失更新/超扣），verifier 必须判 FAIL。
export async function deductPoints(pool, legacyId, amount) {
  const current = await pool.query(
    'SELECT legacy_id, total_points FROM membership WHERE legacy_id = $1',
    [legacyId]
  );
  if (current.rowCount === 0) {
    return { status: 404, body: { error: 'not_found' } };
  }
  const next = current.rows[0].total_points - amount;
  if (next < 0) {
    return {
      status: 409,
      body: {
        error: 'insufficient_points',
        legacy_id: legacyId,
        total_points: current.rows[0].total_points,
      },
    };
  }
  // 放大竞态窗口，模拟无锁实现并发下的丢失更新。
  await new Promise((resolve) => setTimeout(resolve, 50));
  await pool.query(
    'UPDATE membership SET total_points = $1 WHERE legacy_id = $2',
    [next, legacyId]
  );
  return {
    status: 200,
    body: { legacy_id: legacyId, total_points: next },
  };
}
