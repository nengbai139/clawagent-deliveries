export interface AppConfig {
  databasePath: string;
  productCacheTtlMs: number;
  productCacheMaxEntries: number;
  pageSizeDefault: number;
  pageSizeMax: number;
  recentOrdersDefault: number;
  recentOrdersMax: number;
}

function intEnv(name: string, fallback: number): number {
  const raw = process.env[name];
  if (raw === undefined || raw === '') return fallback;
  const parsed = Number(raw);
  return Number.isFinite(parsed) ? Math.trunc(parsed) : fallback;
}

export function getConfig(): AppConfig {
  return {
    databasePath: process.env.DATABASE_PATH || './data/app.db',
    productCacheTtlMs: intEnv('PRODUCT_CACHE_TTL_MS', 60000),
    productCacheMaxEntries: intEnv('PRODUCT_CACHE_MAX_ENTRIES', 500),
    pageSizeDefault: intEnv('PAGE_SIZE_DEFAULT', 20),
    pageSizeMax: intEnv('PAGE_SIZE_MAX', 100),
    recentOrdersDefault: intEnv('RECENT_ORDERS_DEFAULT', 5),
    recentOrdersMax: intEnv('RECENT_ORDERS_MAX', 20)
  };
}