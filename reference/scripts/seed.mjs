import path from 'node:path';
import { openDatabase } from '../src/lib/db/adapter.mjs';

const CATEGORIES = ['electronics', 'apparel', 'home', 'sports', 'books'];
const STATUSES = ['paid', 'shipped', 'pending', 'delivered'];
const BASE_TIME_MS = Date.UTC(2025, 0, 1, 0, 0, 0);

function parseArgs(argv) {
  const args = {
    db: process.env.DATABASE_PATH || './data/app.db',
    products: 200,
    orders: 500,
    itemsPerOrder: 50,
    seed: 20328
  };
  for (let i = 0; i < argv.length; i += 1) {
    const token = argv[i];
    const next = () => argv[++i];
    if (token === '--db') args.db = next();
    else if (token.startsWith('--db=')) args.db = token.slice(5);
    else if (token === '--products') args.products = Number(next());
    else if (token === '--orders') args.orders = Number(next());
    else if (token === '--items-per-order') args.itemsPerOrder = Number(next());
    else if (token === '--seed') args.seed = Number(next());
    else throw new Error(`unknown option: ${token}`);
  }
  for (const key of ['products', 'orders', 'itemsPerOrder', 'seed']) {
    if (!Number.isSafeInteger(args[key]) || args[key] <= 0) {
      throw new Error(`invalid --${key}: ${args[key]}`);
    }
  }
  return args;
}

function mulberry32(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const pad = (value, width) => String(value).padStart(width, '0');

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const dbPath = path.resolve(args.db);
  const db = await openDatabase(dbPath, { writable: true });
  const rng = mulberry32(args.seed);

  // Fail loudly when the schema is absent instead of creating partial state.
  const tables = new Set(
    db.all("SELECT name FROM sqlite_master WHERE type = 'table'").map((r) => r.name)
  );
  for (const required of ['products', 'orders', 'order_items']) {
    if (!tables.has(required)) {
      throw new Error(`missing table ${required}; run "node scripts/migrate.mjs up --db ${args.db}" first`);
    }
  }

  const products = [];
  for (let i = 1; i <= args.products; i += 1) {
    products.push({
      id: i,
      sku: `SKU-${pad(i, 4)}`,
      name: `Product ${pad(i, 4)}`,
      category: CATEGORIES[(i - 1) % CATEGORIES.length],
      priceCents: 1000 + Math.floor(rng() * 49000),
      stock: 10 + Math.floor(rng() * 490),
      description: `Fictional catalog item ${pad(i, 4)} generated for deterministic seed ${args.seed}`,
      createdAt: new Date(BASE_TIME_MS + i * 3600 * 1000).toISOString()
    });
  }

  const orders = [];
  for (let i = 1; i <= args.orders; i += 1) {
    orders.push({
      id: i,
      orderNo: `ORD-${pad(i, 6)}`,
      customer: `Customer ${pad(((i - 1) % 120) + 1, 3)}`,
      status: STATUSES[(i - 1) % STATUSES.length],
      createdAt: new Date(BASE_TIME_MS + i * 1800 * 1000).toISOString()
    });
  }

  db.exec('BEGIN');
  try {
    db.exec('DELETE FROM order_items; DELETE FROM orders; DELETE FROM products;');

    for (const p of products) {
      db.run(
        `INSERT INTO products (id, sku, name, category, price_cents, stock, description, created_at)
         VALUES (?, ?, ?, ?, ?, ?, ?, ?)`,
        [p.id, p.sku, p.name, p.category, p.priceCents, p.stock, p.description, p.createdAt]
      );
    }

    for (const o of orders) {
      db.run(
        `INSERT INTO orders (id, order_no, customer, status, created_at)
         VALUES (?, ?, ?, ?, ?)`,
        [o.id, o.orderNo, o.customer, o.status, o.createdAt]
      );
    }

    let lineId = 0;
    for (let o = 0; o < orders.length; o += 1) {
      const orderId = orders[o].id;
      for (let k = 0; k < args.itemsPerOrder; k += 1) {
        lineId += 1;
        // Deterministic spread across the catalog, then a seeded jitter.
        const productId = 1 + (o * 17 + k * 31 + Math.floor(rng() * 7)) % args.products;
        const product = products[productId - 1];
        const quantity = 1 + Math.floor(rng() * 5);
        db.run(
          `INSERT INTO order_items (id, order_id, product_id, quantity, unit_price_cents)
           VALUES (?, ?, ?, ?, ?)`,
          [lineId, orderId, productId, quantity, product.priceCents]
        );
      }
    }

    db.exec('COMMIT');
  } catch (err) {
    db.exec('ROLLBACK');
    throw err;
  }

  const counts = {
    products: db.get('SELECT COUNT(*) AS n FROM products').n,
    orders: db.get('SELECT COUNT(*) AS n FROM orders').n,
    order_items: db.get('SELECT COUNT(*) AS n FROM order_items').n
  };

  db.persist();
  db.close();
  const relativeDb = path.relative(process.cwd(), dbPath);
  const displayDb = relativeDb && !relativeDb.startsWith('..') ? relativeDb : path.basename(dbPath);
  console.log(
    `seed: done (driver=${db.driver}, db=${displayDb}) ` +
      `products=${counts.products} orders=${counts.orders} order_items=${counts.order_items} seed=${args.seed}`
  );
}

main().catch((err) => {
  console.error(err?.stack || String(err));
  process.exit(1);
});