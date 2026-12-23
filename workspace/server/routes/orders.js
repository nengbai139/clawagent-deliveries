import express from 'express';
import { VALID_STATUS, parseListQuery, parseOrderId, toOrderRow, toItem } from './query.js';

// Initial (unoptimised) implementation:
//   - GET /api/orders loads every order row, sorts/filters in JS, and does an
//     N+1 loop over the users + order_items tables for every row.
//   - GET /api/orders/:id fires a per-item product query (N+1).
export function createOrdersRouter({ db, cache = null }) {
  const router = express.Router();
  const maxPageSize = Number(process.env.MAX_PAGE_SIZE || 100);

  router.get('/', (req, res) => {
    const parsed = parseListQuery(req.query, { maxPageSize });
    if (!parsed.ok) {
      return res.status(400).json({ error: 'invalid_query', details: parsed.details });
    }
    const { page, pageSize, status, userId, include } = parsed;

    // Full table scan: no WHERE / LIMIT pushed down to SQLite.
    const all = db.prepare('SELECT * FROM orders').all();
    let filtered = all;
    if (status !== null) filtered = filtered.filter((o) => o.status === status);
    if (userId !== null) filtered = filtered.filter((o) => o.user_id === userId);
    filtered.sort((a, b) => {
      if (a.created_at === b.created_at) return b.id - a.id;
      return a.created_at < b.created_at ? 1 : -1;
    });

    // N+1: hydrate the user relation with one query per row for every filtered
    // row (before pagination), instead of JOIN users once.
    const withUser = filtered.map((order) => {
      const user = db.prepare('SELECT id, name FROM users WHERE id = ?').get(order.user_id);
      return {
        ...order,
        user_name: user ? user.name : null
      };
    });

    const total = withUser.length;
    const totalPages = Math.ceil(total / pageSize);
    const start = (page - 1) * pageSize;
    const pageRows = withUser.slice(start, start + pageSize);

    // N+1 on the page rows: one COUNT(*) per row (no index on order_items.order_id).
    const data = pageRows.map((order) => {
      const itemCount = db.prepare('SELECT COUNT(*) AS c FROM order_items WHERE order_id = ?').get(order.id).c;
      return toOrderRow({
        id: order.id,
        user_id: order.user_id,
        user_name: order.user_name,
        status: order.status,
        total_cents: order.total_cents,
        item_count: itemCount,
        created_at: order.created_at
      });
    });
    if (include === 'items') {
      for (const row of data) {
        const itemRows = db
          .prepare(
            `SELECT oi.id, oi.order_id, oi.product_id, p.sku, p.name AS product_name,
                    oi.quantity, oi.unit_cents
             FROM order_items oi
             JOIN products p ON p.id = oi.product_id
             WHERE oi.order_id = ?
             ORDER BY oi.id`
          )
          .all(row.id);
        row.items = itemRows.map(toItem);
      }
    }

    res.json({ data, page, pageSize, total, totalPages });
  });

  router.get('/:id', (req, res) => {
    const id = parseOrderId(req.params.id);
    if (id === null) return res.status(400).json({ error: 'invalid_id' });

    const order = db.prepare('SELECT * FROM orders WHERE id = ?').get(id);
    if (!order) return res.status(404).json({ error: 'not_found' });

    const user = db.prepare('SELECT id, name, email, tier FROM users WHERE id = ?').get(order.user_id);
    const itemRows = db.prepare('SELECT * FROM order_items WHERE order_id = ? ORDER BY id').all(id);
    const items = itemRows.map((item) => {
      // N+1: product lookup inside the per-item loop (no index on order_items.order_id either).
      const product = db.prepare('SELECT id, sku, name FROM products WHERE id = ?').get(item.product_id);
      return toItem({
        id: item.id,
        order_id: item.order_id,
        product_id: item.product_id,
        sku: product.sku,
        product_name: product.name,
        quantity: item.quantity,
        unit_cents: item.unit_cents
      });
    });

    res.json({
      id: order.id,
      userId: order.user_id,
      user: { id: user.id, name: user.name, email: user.email, tier: user.tier },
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
    res.json({ id, status });
  });

  return router;
}
