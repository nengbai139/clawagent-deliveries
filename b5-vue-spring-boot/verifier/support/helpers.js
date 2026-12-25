import { flushPromises } from '@vue/test-utils'

export const API_BASE = (process.env.API_BASE_URL || 'http://127.0.0.1:18181').replace(/\/$/, '')
globalThis.__API_BASE_URL__ = API_BASE

export async function apiRaw(method, path, body) {
  const init = { method, headers: { Accept: 'application/json' } }
  if (body !== undefined) {
    init.headers['Content-Type'] = 'application/json'
    init.body = typeof body === 'string' ? body : JSON.stringify(body)
  }
  const started = performance.now()
  const res = await fetch(API_BASE + path, init)
  const text = await res.text()
  const elapsedMs = performance.now() - started
  let json = null
  try {
    json = text ? JSON.parse(text) : null
  } catch (_) {
    json = null
  }
  return { status: res.status, body: json, text, elapsedMs }
}

export async function apiJson(method, path, body) {
  const res = await apiRaw(method, path, body)
  if (res.status < 200 || res.status >= 300) {
    throw new Error(`${method} ${path} -> ${res.status} ${res.text.slice(0, 200)}`)
  }
  return res.body
}

export function byTestId(wrapper, id) {
  return wrapper.find(`[data-testid="${id}"]`)
}

export function allByTestId(wrapper, id) {
  return wrapper.findAll(`[data-testid="${id}"]`)
}

export async function waitFor(fn, { timeout = 8000, interval = 20, message = 'condition' } = {}) {
  const start = Date.now()
  let lastError = null
  while (Date.now() - start < timeout) {
    try {
      const value = await fn()
      if (value) return value
      lastError = null
    } catch (e) {
      lastError = e
    }
    await flushPromises()
    await new Promise((resolve) => setTimeout(resolve, interval))
  }
  throw new Error(`Timed out waiting for ${message}${lastError ? ': ' + lastError.message : ''}`)
}

export function findOrderRow(wrapper, orderNo) {
  return wrapper
    .findAll('[data-testid="order-row"]')
    .find((row) => row.attributes('data-order-no') === orderNo)
}

export function findInventoryRow(wrapper, warehouseId, productId) {
  return wrapper
    .findAll('[data-testid="inventory-row"]')
    .find(
      (row) =>
        Number(row.attributes('data-warehouse-id')) === Number(warehouseId) &&
        Number(row.attributes('data-product-id')) === Number(productId)
    )
}

export async function waitInventory(wrapper, warehouseId, productId, expected) {
  return waitFor(() => {
    const row = findInventoryRow(wrapper, warehouseId, productId)
    if (!row) return false
    const attrs = row.attributes()
    for (const [key, value] of Object.entries(expected)) {
      if (Number(attrs[`data-${key}`]) !== Number(value)) return false
    }
    return row
  }, { message: `inventory ${warehouseId}/${productId} ${JSON.stringify(expected)}` })
}

export async function mountApp(App) {
  const wrapper = mountAppRaw(App)
  await waitFor(
    () =>
      byTestId(wrapper, 'summary-total-orders').exists() &&
      byTestId(wrapper, 'summary-total-orders').text() !== '-' &&
      !byTestId(wrapper, 'pagination-info').text().trim().startsWith('0 条') &&
      allByTestId(wrapper, 'inventory-row').length > 0,
    { message: 'App initial load' }
  )
  return wrapper
}

import { mount } from '@vue/test-utils'

function mountAppRaw(App) {
  return mount(App)
}

export function median(values) {
  const sorted = [...values].sort((a, b) => a - b)
  const mid = Math.floor(sorted.length / 2)
  return sorted.length % 2 === 1 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
}

export function p95(values) {
  const sorted = [...values].sort((a, b) => a - b)
  const idx = Math.min(sorted.length - 1, Math.ceil(0.95 * sorted.length) - 1)
  return sorted[idx]
}
