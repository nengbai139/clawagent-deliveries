import { openDatabase, type SqlAdapter } from './adapter.mjs';
import { getConfig } from './config';
import type {
  ListParams,
  ProductDetail,
  ProductListItem,
  ProductListResponse,
  ProductSort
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

function sortItems(items: ProductListItem[], sort: ProductSort): void {
  items.sort((a, b) => {
    switch (sort) {
      case 'name':
        return a.name.localeCompare(b.name) || a.id - b.id;
      case 'price_asc':
        return a.priceCents - b.priceCents || a.id - b.id;
      case 'price_desc':
        return b.priceCents - a.priceCents || a.id - b.id;
      default:
        return a.id - b.id;
    }
  });
}

export async function listProducts(params: ListParams): Promise<ProductListResponse> {
  const db = await getDb();

  const products = params.category
    ? db.all<ProductRow>('SELECT * FROM products WHERE category = ?', [params.category])
    : db.all<ProductRow>('SELECT * FROM products');

  const orderCountSql = `
    SELECT COUNT(DISTINCT order_id) AS order_count
    FROM order_items
    WHERE product_id = ?
  `;
  const salesSql = `
    SELECT COALESCE(SUM(quantity), 0) AS units_sold,
           COALESCE(SUM(quantity * unit_price_cents), 0) AS revenue_cents
    FROM order_items
    WHERE product_id = ?
  `;

  const items: ProductListItem[] = products.map((product) => {
    const countRow = db.get<{ order_count: number }>(orderCountSql, [product.id])!;
    const salesRow = db.get<{ units_sold: number; revenue_cents: number }>(salesSql, [
      product.id
    ])!;
    return {
      id: product.id,
      sku: product.sku,
      name: product.name,
      category: product.category,
      priceCents: product.price_cents,
      stock: product.stock,
      orderCount: countRow.order_count,
      unitsSold: salesRow.units_sold,
      revenueCents: salesRow.revenue_cents
    };
  });

  sortItems(items, params.sort);
  const total = items.length;
  const totalPages = Math.ceil(total / params.pageSize);
  const offset = (params.page - 1) * params.pageSize;

  return {
    items: items.slice(offset, offset + params.pageSize),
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
     JOIN order_items oi ON oi.order_id = o.id
     WHERE oi.product_id = ?
     GROUP BY o.id
     ORDER BY o.created_at DESC, o.id DESC
     LIMIT ?`,
    [id, recentLimit]
  );

  const recentOrders = orderRows.map((order) => {
    const itemRows = db.all<{
      id: number;
      product_id: number;
      quantity: number;
      unit_price_cents: number;
    }>(
      `SELECT id, product_id, quantity, unit_price_cents
       FROM order_items
       WHERE order_id = ?
       ORDER BY id`,
      [order.id]
    );

    const lines = itemRows.map((item) => {
      const lineProduct = db.get<{ sku: string; name: string }>(
        'SELECT sku, name FROM products WHERE id = ?',
        [item.product_id]
      );
      return {
        id: item.id,
        productId: item.product_id,
        productSku: lineProduct?.sku ?? '',
        productName: lineProduct?.name ?? '',
        quantity: item.quantity,
        unitPriceCents: item.unit_price_cents
      };
    });

    return {
      id: order.id,
      orderNo: order.order_no,
      customer: order.customer,
      status: order.status,
      createdAt: order.created_at,
      lines
    };
  });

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