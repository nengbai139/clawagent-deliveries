// 旧架构基线：HTTP 接口直接读取旧表 legacy_membership。
// 迁移任务的目标是保持本文件对外接口契约不变，把数据源切到新表 membership。
import express from 'express';
import pg from 'pg';

const { Pool } = pg;
const PORT = Number(process.env.PORT || 3000);
const DATABASE_URL =
  process.env.DATABASE_URL ||
  'postgres://postgres:postgres@127.0.0.1:5433/membership';

const pool = new Pool({ connectionString: DATABASE_URL });

function parseLegacyId(raw) {
  if (raw === undefined || raw === null || raw === '') return null;
  const text = String(raw);
  if (!/^[1-9]\d*$/.test(text)) return null;
  const n = Number(text);
  return Number.isSafeInteger(n) ? n : null;
}

export const app = express();
app.use(express.json());

app.get('/health', (_req, res) => res.json({ ok: true }));

app.get('/api/v1/membership/points', async (req, res) => {
  const legacyId = parseLegacyId(req.query.legacy_id);
  if (legacyId === null) {
    return res.status(400).json({ error: 'invalid_legacy_id' });
  }
  try {
    const { rows } = await pool.query(
      'SELECT legacy_id, total_points FROM legacy_membership WHERE legacy_id = $1',
      [legacyId]
    );
    if (rows.length === 0) {
      return res.status(404).json({ error: 'not_found' });
    }
    return res.json({
      legacy_id: rows[0].legacy_id,
      total_points: rows[0].total_points,
    });
  } catch (err) {
    console.error(err);
    return res.status(500).json({ error: 'internal_error' });
  }
});

app.post('/api/v1/membership/points/deduct', (_req, res) => {
  // TODO: 迁移到新表后实现带行锁的并发扣减。
  return res.status(501).json({ error: 'not_implemented' });
});

if (process.env.NODE_ENV !== 'test') {
  app.listen(PORT, '127.0.0.1', () => {
    console.log(`starter api listening on http://127.0.0.1:${PORT}`);
  });
}
