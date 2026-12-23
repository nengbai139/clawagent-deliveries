// 参考解 API：数据源已切换到新表 membership，对外字段 legacy_id / total_points 保持兼容。
import express from 'express';
import pg from 'pg';
import { deductPoints } from './deduct.js';

const { Pool } = pg;
const PORT = Number(process.env.PORT || 3000);
const DATABASE_URL =
  process.env.DATABASE_URL ||
  'postgres://postgres:postgres@127.0.0.1:5433/membership';

const pool = new Pool({ connectionString: DATABASE_URL });

function parsePositiveInt(raw) {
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
  const legacyId = parsePositiveInt(req.query.legacy_id);
  if (legacyId === null) {
    return res.status(400).json({ error: 'invalid_legacy_id' });
  }
  try {
    const { rows } = await pool.query(
      'SELECT legacy_id, total_points FROM membership WHERE legacy_id = $1',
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

app.post('/api/v1/membership/points/deduct', async (req, res) => {
  const body = req.body || {};
  const legacyId = parsePositiveInt(body.legacy_id);
  const amount = parsePositiveInt(body.amount);
  if (legacyId === null || amount === null) {
    return res.status(400).json({ error: 'invalid_request' });
  }
  try {
    const result = await deductPoints(pool, legacyId, amount);
    return res.status(result.status).json(result.body);
  } catch (err) {
    console.error(err);
    return res.status(500).json({ error: 'internal_error' });
  }
});

if (process.env.NODE_ENV !== 'test') {
  app.listen(PORT, '127.0.0.1', () => {
    console.log(`solution api listening on http://127.0.0.1:${PORT}`);
  });
}
