// Deterministic fictional seed data for the order list mini program.
// All values are synthetic; no real production data is used.
const SEED = 20240521;
const MOD = 2147483647;
const MULT = 48271;
const BASE_TS = Date.UTC(2025, 0, 1, 0, 0, 0);
const DAY_MS = 86400000;

function generateOrders(count = 500) {
  let state = SEED;
  const next = () => {
    state = (state * MULT) % MOD;
    return state;
  };
  const orders = [];
  for (let i = 0; i < count; i++) {
    const order_id = 'ORD-' + String(100000 + i);
    const sku_id = 'SKU-' + String(1000 + (next() % 9000));
    const price_cents = 100 + (next() % 99900);
    const dayOffset = next() % 30;
    const msOffset = next() % DAY_MS;
    const created_at = new Date(BASE_TS + dayOffset * DAY_MS + msOffset).toISOString();
    orders.push({ order_id, sku_id, price_cents, created_at });
  }
  return orders;
}

module.exports = { generateOrders, SEED };
