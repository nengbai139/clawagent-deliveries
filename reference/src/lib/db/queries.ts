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
  cache.clear();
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

interface ProductListRow extends ProductRow {
  order_count: number;
  units_sold: number;
  revenue_cents: number;
}

interface StatsRow {
  order_count: number;
  units_sold: number;
  revenue_cents: number;
}

interface CacheEntry {
  expiresAt: number;
  value: ProductListResponse;
}

const cache = new Map<string, CacheEntry>();

export function clearProductCache(): void {
  cache.clear();
}

function cacheKey(params: ListParams): string {
  return JSON.stringify([
    params.page,
    params.pageSize,
    params.category ?? null,
    params.sort
  ]);
}

function cacheGet(key: string, ttlMs: number): ProductListResponse | null {
  if (ttlMs <= 0) return null;
  const entry = cache.get(key);
  if (!entry) return null;
  if (entry.expiresAt <= Date.now()) {
    cache.delete(key);
    return null;
  }
  return entry.value;
}

function cacheSet(key: string, value: ProductListResponse, ttlMs: number, maxEntries: number): void {
  if (ttlMs <= 0) return;
  if (cache.size >= maxEntries && !cache.has(key)) {
    const oldestKey = cache.keys().next().value;
    if (oldestKey !== undefined) cache.delete(oldestKey);
  }
  cache.set(key, { expiresAt: Date.now() + ttlMs, value });
}

function orderByClause(sort: ListParams['sort']): string {
  switch (sort) {
    case 'name':
      return 'p.name ASC, p.id ASC';
    case 'price_asc':
      return 'p.price_cents ASC, p.id ASC';
    case 'price_desc':
      return 'p.price_cents DESC, p.id ASC';
    default:
      return 'p.id ASC';
  }
}

export async function listProducts(params: ListParams): Promise<ProductListResponse> {
  const config = getConfig();
  const key = cacheKey(params);
  const cached = cacheGet(key, config.productCacheTtlMs);
  if (cached) return cached;

  const db = await getDb();
  const where = params.category ? 'WHERE p.category = ?' : '';
  const filterParams = params.category ? [params.category] : [];

  const totalRow = db.get<{ total: number }>(
    `SELECT COUNT(*) AS total FROM products p ${where}`,
    filterParams
  );
  const total = totalRow?.total ?? 0;
  const totalPages = Math.ceil(total / params.pageSize);
  const offset = (params.page - 1) * params.pageSize;

  const rows = db.all<ProductListRow>(
    `SELECT p.id, p.sku, p.name, p.category, p.price_cents, p.stock, p.description, p.created_at,
            COALESCE(s.order_count, 0) AS order_count,
            COALESCE(s.units_sold, 0) AS units_sold,
            COALESCE(s.revenue_cents, 0) AS revenue_cents
     FROM products p
     LEFT JOIN (
       SELECT product_id,
              COUNT(DISTINCT order_id) AS order_count,
              SUM(quantity) AS units_sold,
              SUM(quantity * unit_price_cents) AS revenue_cents
       FROM order_items
       GROUP BY product_id
     ) s ON s.product_id = p.id
     ${where}
     ORDER BY ${orderByClause(params.sort)}
     LIMIT ? OFFSET ?`,
    [...filterParams, params.pageSize, offset]
  );

  const items: ProductListItem[] = rows.map((row) => ({
    id: row.id,
    sku: row.sku,
    name: row.name,
    category: row.category,
    priceCents: row.price_cents,
    stock: row.stock,
    orderCount: row.order_count,
    unitsSold: row.units_sold,
    revenueCents: row.revenue_cents
  }));

  const result: ProductListResponse = {
    items,
    page: params.page,
    pageSize: params.pageSize,
    total,
    totalPages
  };
  cacheSet(key, result, config.productCacheTtlMs, config.productCacheMaxEntries);
  return result;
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
     JOIN order_items oi ON oi.order_id = o.id
     WHERE oi.product_id = ?
     GROUP BY o.id
     ORDER BY o.created_at DESC, o.id DESC
     LIMIT ?`,
    [id, recentLimit]
  );

  const recentOrders: RecentOrder[] = [];
  if (orderRows.length > 0) {
    const orderIds = orderRows.map((o) => o.id);
    const placeholders = orderIds.map(() => '?').join(', ');
    const itemRows = db.all<{
      id: number;
      order_id: number;
      product_id: number;
      quantity: number;
      unit_price_cents: number;
    }>(
      `SELECT id, order_id, product_id, quantity, unit_price_cents
       FROM order_items
       WHERE order_id IN (${placeholders})
       ORDER BY order_id, id`,
      orderIds
    );

    const productIds = [...new Set(itemRows.map((item) => item.product_id))];
    const productPlaceholders = productIds.map(() => '?').join(', ');
    const productRows = db.all<{ id: number; sku: string; name: string }>(
      `SELECT id, sku, name FROM products WHERE id IN (${productPlaceholders})`,
      productIds
    );
    const productMap = new Map(productRows.map((p) => [p.id, p]));
    const itemsByOrder = new Map<number, OrderLine[]>();
    for (const item of itemRows) {
      const lineProduct = productMap.get(item.product_id);
      const line: OrderLine = {
        id: item.id,
        productId: item.product_id,
        productSku: lineProduct?.sku ?? '',
        productName: lineProduct?.name ?? '',
        quantity: item.quantity,
        unitPriceCents: item.unit_price_cents
      };
      const list = itemsByOrder.get(item.order_id);
      if (list) list.push(line);
      else itemsByOrder.set(item.order_id, [line]);
    }

    for (const order of orderRows) {
      recentOrders.push({
        id: order.id,
        orderNo: order.order_no,
        customer: order.customer,
        status: order.status,
        createdAt: order.created_at,
        lines: itemsByOrder.get(order.id) ?? []
      });
    }
  }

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