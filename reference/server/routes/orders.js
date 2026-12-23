import express from 'express';
import { VALID_STATUS, parseListQuery, parseOrderId, toOrderRow, toItem } from './query.js';

// Reference implementation:
//   - list: WHERE / ORDER BY / LIMIT pushed down to SQLite, JOIN users,
//     correlated item count backed by idx_order_items_order_id_id, optional
//     batch IN(...) item fetch for the current page only, plus TTL cache.
//   - detail: 2 queries total (order+user JOIN, items JOIN products).
//   - PATCH: updates the row and clears the list cache.
export function createOrdersRouter({ db, cache = null }) {
  const router = express.Router();
  const maxPageSize = Number(process.env.MAX_PAGE_SIZE || 100);

  function buildWhere(status, userId) {
    const clauses = [];
    const args = [];
    if (status !== null) {
      clauses.push('o.status = ?');
      args.push(status);
    }
    if (userId !== null) {
      clauses.push('o.user_id = ?');
      args.push(userId);
    }
    return { whereSql: clauses.length ? ` WHERE ${clauses.join(' AND ')}` : '', args };
  }

  router.get('/', (req, res) => {
    const parsed = parseListQuery(req.query, { maxPageSize });
    if (!parsed.ok) {
      return res.status(400).json({ error: 'invalid_query', details: parsed.details });
    }
    const { page, pageSize, status, userId, include } = parsed;

    const cacheKey = JSON.stringify({ page, pageSize, status, userId, include });
    const cached = cache ? cache.get(cacheKey) : undefined;
    if (cached !== undefined) {
      return res.json(cached);
    }

    const { whereSql, args } = buildWhere(status, userId);
    const total = db
      .prepare(`SELECT COUNT(*) AS c FROM orders o${whereSql}`)
      .get(...args).c;
    const totalPages = Math.ceil(total / pageSize);

    const rows = db
      .prepare(
        `SELECT o.id, o.user_id, u.name AS user_name, o.status, o.total_cents, o.created_at,
                (SELECT COUNT(*) FROM order_items oi WHERE oi.order_id = o.id) AS item_count
         FROM orders o
         JOIN users u ON u.id = o.user_id${whereSql}
         ORDER BY o.created_at DESC, o.id DESC
         LIMIT ? OFFSET ?`
      )
      .all(...args, pageSize, (page - 1) * pageSize);

    const data = rows.map(toOrderRow);

    if (include === 'items' && data.length > 0) {
      const ids = data.map((row) => row.id);
      const placeholders = ids.map(() => '?').join(',');
      const itemRows = db
        .prepare(
          `SELECT oi.id, oi.order_id, oi.product_id, p.sku, p.name AS product_name,
                  oi.quantity, oi.unit_cents
           FROM order_items oi
           JOIN products p ON p.id = oi.product_id
           WHERE oi.order_id IN (${placeholders})
           ORDER BY oi.order_id, oi.id`
        )
        .all(...ids);
      const byOrder = new Map();
      for (const itemRow of itemRows) {
        const item = toItem(itemRow);
        if (!byOrder.has(item.orderId)) byOrder.set(item.orderId, []);
        byOrder.get(item.orderId).push(item);
      }
      for (const row of data) {
        row.items = byOrder.get(row.id) || [];
      }
    }

    const payload = { data, page, pageSize, total, totalPages };
    if (cache) cache.set(cacheKey, payload);
    res.json(payload);
  });

  router.get('/:id', (req, res) => {
    const id = parseOrderId(req.params.id);
    if (id === null) return res.status(400).json({ error: 'invalid_id' });

    const order = db
      .prepare(
        `SELECT o.id, o.user_id, o.status, o.total_cents, o.created_at,
                u.name AS user_name, u.email AS user_email, u.tier AS user_tier
         FROM orders o
         JOIN users u ON u.id = o.user_id
         WHERE o.id = ?`
      )
      .get(id);
    if (!order) return res.status(404).json({ error: 'not_found' });

    const items = db
      .prepare(
        `SELECT oi.id, oi.order_id, oi.product_id, p.sku, p.name AS product_name,
                oi.quantity, oi.unit_cents
         FROM order_items oi
         JOIN products p ON p.id = oi.product_id
         WHERE oi.order_id = ?
         ORDER BY oi.id`
      )
      .all(id)
      .map(toItem);

    res.json({
      id: order.id,
      userId: order.user_id,
      user: { id: order.user_id, name: order.user_name, email: order.user_email, tier: order.user_tier },
      status: order.status,
      totalCents: order.total_cents,
      itemCount: items.length,
      createdAt: order.created_at,
      items
    });
  });

  router.patch('/:id', (req, res) => {
    const id = parseOrderId(req.params.id);
    if (id === null) return res.status(400).json({ error: 'invalid_id' });
    const status = req.body && req.body.status;
    if (!VALID_STATUS.includes(status)) return res.status(400).json({ error: 'invalid_status' });

    const info = db.prepare('UPDATE orders SET status = ? WHERE id = ?').run(status, id);
    if (info.changes === 0) return res.status(404).json({ error: 'not_found' });
    if (cache) cache.clear();
    res.json({ id, status });
  });

  return router;
}
