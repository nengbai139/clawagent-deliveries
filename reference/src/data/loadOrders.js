/**
 * Load one page of orders for the Orders page (reference implementation).
 *
 * Contract (shared with the initial workspace and exercised by the verifier):
 *   loadOrdersPage(fetchImpl, { page, pageSize, baseUrl })
 *     -> { data: Array<Row & { items: Item[] }>, page, pageSize, total, totalPages }
 *
 * Optimisation: a single request with `include=items`; the server returns the
 * page rows with their items in one batch instead of one detail call per row.
 */
export async function loadOrdersPage(fetchImpl, options = {}) {
  const { page = 1, pageSize = 20, baseUrl = '' } = options;
  const res = await fetchImpl(
    `${baseUrl}/api/orders?page=${page}&pageSize=${pageSize}&include=items`
  );
  if (!res.ok) {
    throw new Error(`list request failed: HTTP ${res.status}`);
  }
  return res.json();
}
