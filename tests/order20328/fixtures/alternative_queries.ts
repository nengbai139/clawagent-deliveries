// Alternative correct implementation used by the order 20328 delivery tests.
// It deliberately differs from reference/src/lib/db/queries.ts:
//   - listProducts paginates first, then aggregates stats only for the page ids
//   - no in-memory cache at all
//   - getProductById joins order_items with products in a single batch query
import { openDatabase, type SqlAdapter } from './adapter.mjs';
import { getConfig } from './config';
import type {
  ListParams,
  ProductDetail,
  ProductListItem,
  ProductListResponse,
  RecentOrder,
  OrderLine
} from '../types';

let dbPromise: Promise<SqlAdapter> | null = null;

export function getDb(): Promise<SqlAdapter> {
  if (!dbPromise) {
    dbPromise = openDatabase(getConfig().databasePath, { writable: false });
  }
  return dbPromise;
}

export async function closeDb(): Promise<void> {
  if (dbPromise) {
    const db = await dbPromise;
    db.close();
    dbPromise = null;
  }
}

export function clearProductCache(): void {
  // no cache in this implementation
}

interface ProductRow {
  id: number;
  sku: string;
  name: string;
  category: string;
  price_cents: number;
  stock: number;
  description: string;
  created_at: string;
}

interface StatsRow {
  order_count: number;
  units_sold: number;
  revenue_cents: number;
}

function orderByClause(sort: ListParams['sort']): string {
  switch (sort) {
    case 'name':
      return 'name ASC, id ASC';
    case 'price_asc':
      return 'price_cents ASC, id ASC';
    case 'price_desc':
      return 'price_cents DESC, id ASC';
    default:
      return 'id ASC';
  }
}

export async function listProducts(params: ListParams): Promise<ProductListResponse> {
  const db = await getDb();
  const where = params.category ? 'WHERE category = ?' : '';
  const filterParams = params.category ? [params.category] : [];

  const total = db.get<{ total: number }>(
    `SELECT COUNT(*) AS total FROM products ${where}`,
    filterParams
  )!.total;
  const totalPages = Math.ceil(total / params.pageSize);
  const offset = (params.page - 1) * params.pageSize;

  const pageProducts = db.all<ProductRow>(
    `SELECT * FROM products ${where} ORDER BY ${orderByClause(params.sort)} LIMIT ? OFFSET ?`,
    [...filterParams, params.pageSize, offset]
  );

  let statsByProduct = new Map<number, StatsRow>();
  if (pageProducts.length > 0) {
    const ids = pageProducts.map((p) => p.id);
    const placeholders = ids.map(() => '?').join(', ');
    const rows = db.all<StatsRow & { product_id: number }>(
      `SELECT product_id,
              COUNT(DISTINCT order_id) AS order_count,
              COALESCE(SUM(quantity), 0) AS units_sold,
              COALESCE(SUM(quantity * unit_price_cents), 0) AS revenue_cents
       FROM order_items
       WHERE product_id IN (${placeholders})
       GROUP BY product_id`,
      ids
    );
    statsByProduct = new Map(rows.map((r) => [r.product_id, r]));
  }

  const items: ProductListItem[] = pageProducts.map((product) => {
    const stats = statsByProduct.get(product.id) ?? {
      order_count: 0,
      units_sold: 0,
      revenue_cents: 0
    };
    return {
      id: product.id,
      sku: product.sku,
      name: product.name,
      category: product.category,
      priceCents: product.price_cents,
      stock: product.stock,
      orderCount: stats.order_count,
      unitsSold: stats.units_sold,
      revenueCents: stats.revenue_cents
    };
  });

  return {
    items,
    page: params.page,
    pageSize: params.pageSize,
    total,
    totalPages
  };
}

export async function getProductById(
  id: number,
  recentLimit: number
): Promise<ProductDetail | null> {
  const db = await getDb();
  const product = db.get<ProductRow>('SELECT * FROM products WHERE id = ?', [id]);
  if (!product) return null;

  const stats = db.get<StatsRow>(
    `SELECT COUNT(DISTINCT order_id) AS order_count,
            COALESCE(SUM(quantity), 0) AS units_sold,
            COALESCE(SUM(quantity * unit_price_cents), 0) AS revenue_cents
     FROM order_items
     WHERE product_id = ?`,
    [id]
  )!;

  const orderRows = db.all<{
    id: number;
    order_no: string;
    customer: string;
    status: string;
    created_at: string;
  }>(
    `SELECT o.id, o.order_no, o.customer, o.status, o.created_at
     FROM orders o
     WHERE o.id IN (SELECT order_id FROM order_items WHERE product_id = ?)
     ORDER BY o.created_at DESC, o.id DESC
     LIMIT ?`,
    [id, recentLimit]
  );

  const orderIds = orderRows.map((o) => o.id);
  const linesByOrder = new Map<number, OrderLine[]>();
  if (orderIds.length > 0) {
    const placeholders = orderIds.map(() => '?').join(', ');
    const joined = db.all<{
      order_id: number;
      id: number;
      product_id: number;
      quantity: number;
      unit_price_cents: number;
      product_sku: string;
      product_name: string;
    }>(
      `SELECT oi.order_id, oi.id, oi.product_id, oi.quantity, oi.unit_price_cents,
              p.sku AS product_sku, p.name AS product_name
       FROM order_items oi
       JOIN products p ON p.id = oi.product_id
       WHERE oi.order_id IN (${placeholders})
       ORDER BY oi.order_id, oi.id`,
      orderIds
    );
    for (const row of joined) {
      const line: OrderLine = {
        id: row.id,
        productId: row.product_id,
        productSku: row.product_sku,
        productName: row.product_name,
        quantity: row.quantity,
        unitPriceCents: row.unit_price_cents
      };
      const existing = linesByOrder.get(row.order_id);
      if (existing) existing.push(line);
      else linesByOrder.set(row.order_id, [line]);
    }
  }

  const recentOrders: RecentOrder[] = orderRows.map((order) => ({
    id: order.id,
    orderNo: order.order_no,
    customer: order.customer,
    status: order.status,
    createdAt: order.created_at,
    lines: linesByOrder.get(order.id) ?? []
  }));

  return {
    id: product.id,
    sku: product.sku,
    name: product.name,
    category: product.category,
    priceCents: product.price_cents,
    stock: product.stock,
    description: product.description,
    createdAt: product.created_at,
    stats: {
      orderCount: stats.order_count,
      unitsSold: stats.units_sold,
      revenueCents: stats.revenue_cents
    },
    recentOrders
  };
}