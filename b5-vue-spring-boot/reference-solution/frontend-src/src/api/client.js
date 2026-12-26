export function getApiBase() {
  if (globalThis.__API_BASE_URL__) return globalThis.__API_BASE_URL__
  const env = (import.meta && import.meta.env) || {}
  return env.VITE_API_BASE_URL || 'http://127.0.0.1:18181'
}

async function request(method, path, body) {
  const headers = { Accept: 'application/json' }
  const init = { method, headers }
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    init.body = JSON.stringify(body)
  }
  const res = await fetch(getApiBase() + path, init)
  let payload = null
  try {
    payload = await res.json()
  } catch (_) {
    payload = null
  }
  if (!res.ok) {
    const err = new Error((payload && payload.message) || `HTTP ${res.status}`)
    err.status = res.status
    err.code = (payload && payload.code) || 'HTTP_ERROR'
    err.details = (payload && payload.details) || []
    throw err
  }
  return payload
}

export const api = {
  fetchWarehouses: () => request('GET', '/api/warehouses'),
  fetchProducts: () => request('GET', '/api/products'),
  fetchDashboard: () => request('GET', '/api/dashboard/summary'),
  fetchOrders: (query = '') => request('GET', `/api/orders${query ? '?' + query : ''}`),
  fetchOrder: (id) => request('GET', `/api/orders/${id}`),
  createOrder: (payload) => request('POST', '/api/orders', payload),
  updateOrder: (id, payload) => request('PUT', `/api/orders/${id}`, payload),
  submitOrder: (id) => request('POST', `/api/orders/${id}/submit`),
  approveOrder: (id, approvedBy) => request('POST', `/api/orders/${id}/approve`, { approvedBy }),
  rejectOrder: (id, approvedBy, reason) =>
    request('POST', `/api/orders/${id}/reject`, { approvedBy, reason }),
  cancelOrder: (id) => request('POST', `/api/orders/${id}/cancel`),
  fetchInventory: (params = {}) => {
    const qs = new URLSearchParams()
    if (params.warehouseId) qs.set('warehouseId', params.warehouseId)
    if (params.lowStockOnly) qs.set('lowStockOnly', 'true')
    const q = qs.toString()
    return request('GET', `/api/inventory${q ? '?' + q : ''}`)
  }
}
