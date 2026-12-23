// TTL cache for order list responses.
// Configured by environment variables:
//   CACHE_TTL_MS      (default 5000; 0 disables the cache -> rollback value)
//   CACHE_MAX_ENTRIES (default 500)
export function createTtlCache(options = {}) {
  const ttlMs = options.ttlMs ?? Number(process.env.CACHE_TTL_MS ?? 5000);
  const maxEntries = options.maxEntries ?? Number(process.env.CACHE_MAX_ENTRIES ?? 500);
  const store = new Map();

  return {
    get(key) {
      if (!(ttlMs > 0)) return undefined;
      const entry = store.get(key);
      if (!entry) return undefined;
      if (Date.now() >= entry.expiresAt) {
        store.delete(key);
        return undefined;
      }
      return entry.value;
    },
    set(key, value) {
      if (!(ttlMs > 0) || !(maxEntries > 0)) return;
      if (store.has(key)) store.delete(key);
      while (store.size >= maxEntries) {
        const oldest = store.keys().next().value;
        store.delete(oldest);
      }
      store.set(key, { value, expiresAt: Date.now() + ttlMs });
    },
    clear() {
      store.clear();
    },
    stats() {
      return { ttlMs, maxEntries, size: store.size };
    }
  };
}
