/**
 * Load one page of orders for the Orders page.
 *
 * Contract (shared with the reference solution and exercised by the verifier):
 *   loadOrdersPage(fetchImpl, { page, pageSize, baseUrl })
 *     -> { data: Array<Row & { items: Item[] }>, page, pageSize, total, totalPages }
 *
 * NOTE (initial workspace): after fetching the page it issues one detail request
 * per row. This is the frontend-side N+1 amplification the task asks to remove.
 */
export async function loadOrdersPage(fetchImpl, options = {}) {
  const { page = 1, pageSize = 20, baseUrl = '' } = options;
  const listRes = await fetchImpl(`${baseUrl}/api/orders?page=${page}&pageSize=${pageSize}`);
  if (!listRes.ok) {
    throw new Error(`list request failed: HTTP ${listRes.status}`);
  }
  const body = await listRes.json();
  const data = [];
  for (const row of body.data) {
    const detailRes = await fetchImpl(`${baseUrl}/api/orders/${row.id}`);
    if (!detailRes.ok) {
      throw new Error(`detail request failed for ${row.id}: HTTP ${detailRes.status}`);
    }
    const detail = await detailRes.json();
    data.push({ ...row, items: detail.items });
  }
  return { ...body, data };
}
