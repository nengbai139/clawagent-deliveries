import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import ProductList from '../components/ProductList.vue'

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body
  }
}

function installFetch({ products = [], orders = [], postHandler = null } = {}) {
  global.fetch = vi.fn(async (url, options = {}) => {
    const method = (options.method || 'GET').toUpperCase()
    if (method === 'GET' && url === '/api/products') return jsonResponse(200, products)
    if (method === 'GET' && url === '/api/orders') return jsonResponse(200, orders)
    if (method === 'POST' && url === '/api/orders') {
      const payload = JSON.parse(options.body)
      if (postHandler) return postHandler(payload, options)
      return jsonResponse(201, {
        id: 999,
        orderNo: 'SO-2026-TEST01',
        customerName: payload.customerName,
        customerPhone: payload.customerPhone,
        totalCents: 0,
        status: 'PENDING',
        createdAt: '2026-01-01T10:00:00',
        items: []
      })
    }
    throw new Error(`unexpected fetch: ${method} ${url}`)
  })
}

async function settle() {
  await flushPromises()
  await flushPromises()
}

beforeEach(() => {
  vi.restoreAllMocks()
})

describe('ProductList', () => {
  it('renders products and orders with totals', async () => {
    const products = [
      { id: 1, sku: 'P-001', name: '陶瓷马克杯', priceCents: 1280, stock: 40, active: true },
      { id: 2, sku: 'P-002', name: '棉麻购物袋', priceCents: 990, stock: 35, active: true }
    ]
    const orders = [
      {
        id: 1, orderNo: 'SO-2024-0001', customerName: '陈晓', customerPhone: '13800000001',
        totalCents: 2560, status: 'PAID', createdAt: '2024-01-02T10:00:00',
        items: [{ id: 1, productId: 1, productName: '陶瓷马克杯', unitPriceCents: 1280, quantity: 2, lineTotalCents: 2560 }]
      },
      {
        id: 2, orderNo: 'SO-2024-1001', customerName: '王磊', customerPhone: '13500001001',
        totalCents: 3960, status: 'PENDING', createdAt: '2024-02-01T09:30:00',
        items: [
          { id: 2, productId: 6, productName: '木质杯垫套装', unitPriceCents: 890, quantity: 2, lineTotalCents: 1780 },
          { id: 3, productId: 8, productName: '香薰蜡烛', unitPriceCents: 2180, quantity: 1, lineTotalCents: 2180 }
        ]
      }
    ]
    installFetch({ products, orders })
    const wrapper = mount(ProductList)
    await settle()

    expect(wrapper.find('[data-testid="product-list"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="product-item-1"]').text()).toContain('陶瓷马克杯')
    expect(wrapper.find('[data-testid="product-item-1"]').text()).toContain('¥12.80')
    expect(wrapper.find('[data-testid="product-item-2"]').exists()).toBe(true)
    expect(wrapper.findAll('[data-testid^="product-item-"]').length).toBe(2)

    expect(wrapper.find('[data-testid="order-row-SO-2024-0001"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="order-total-SO-2024-0001"]').text()).toBe('¥25.60')
    expect(wrapper.find('[data-testid="order-row-SO-2024-1001"]').exists()).toBe(true)
    expect(wrapper.findAll('[data-testid^="order-item-SO-2024-1001-"]').length).toBe(2)
    expect(wrapper.find('[data-testid="order-total-SO-2024-1001"]').text()).toBe('¥39.60')
  })

  it('adds multiple items to cart and submits multi-item order', async () => {
    const products = [
      { id: 1, sku: 'P-001', name: '陶瓷马克杯', priceCents: 1000, stock: 10, active: true },
      { id: 2, sku: 'P-002', name: '棉麻购物袋', priceCents: 2500, stock: 5, active: true }
    ]
    let submitted = null
    installFetch({
      products,
      orders: [],
      postHandler: (payload) => {
        submitted = payload
        return jsonResponse(201, {
          id: 99,
          orderNo: 'SO-2026-ABC123',
          customerName: payload.customerName,
          customerPhone: payload.customerPhone,
          totalCents: 6000,
          status: 'PENDING',
          createdAt: '2026-01-01T10:00:00',
          items: [
            { id: 101, productId: 2, productName: '棉麻购物袋', unitPriceCents: 2500, quantity: 2, lineTotalCents: 5000 },
            { id: 102, productId: 1, productName: '陶瓷马克杯', unitPriceCents: 1000, quantity: 1, lineTotalCents: 1000 }
          ]
        })
      }
    })
    const wrapper = mount(ProductList)
    await settle()

    await wrapper.find('[data-testid="qty-input-2"]').setValue('2')
    await wrapper.find('[data-testid="add-to-cart-2"]').trigger('click')
    await wrapper.find('[data-testid="add-to-cart-1"]').trigger('click')

    expect(wrapper.find('[data-testid="cart-item-1"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="cart-item-2"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="cart-total"]').text()).toBe('¥60.00')

    await wrapper.find('[data-testid="customer-name"]').setValue('王小明')
    await wrapper.find('[data-testid="customer-phone"]').setValue('13800000009')
    await wrapper.find('[data-testid="submit-order"]').trigger('click')
    await settle()

    const postCalls = global.fetch.mock.calls.filter(([url, options = {}]) =>
      url === '/api/orders' && (options.method || 'GET').toUpperCase() === 'POST'
    )
    expect(postCalls.length).toBe(1)
    expect(submitted.customerName).toBe('王小明')
    expect(submitted.customerPhone).toBe('13800000009')
    expect(Array.isArray(submitted.items)).toBe(true)
    expect(submitted.items.length).toBe(2)
    const byProduct = Object.fromEntries(submitted.items.map((i) => [i.productId, i.quantity]))
    expect(byProduct).toEqual({ 1: 1, 2: 2 })
    for (const item of submitted.items) {
      expect(Object.keys(item)).not.toContain('unitPriceCents')
      expect(Object.keys(item)).not.toContain('lineTotalCents')
    }

    expect(wrapper.find('[data-testid="order-row-SO-2026-ABC123"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="cart-empty"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="success-message"]').exists()).toBe(true)
  })

  it('shows validation errors and does not submit', async () => {
    const products = [
      { id: 1, sku: 'P-001', name: '陶瓷马克杯', priceCents: 1000, stock: 5, active: true }
    ]
    installFetch({ products, orders: [] })
    const wrapper = mount(ProductList)
    await settle()

    const postCount = () =>
      global.fetch.mock.calls.filter(([url, options = {}]) =>
        url === '/api/orders' && (options.method || 'GET').toUpperCase() === 'POST'
      ).length

    await wrapper.find('[data-testid="submit-order"]').trigger('click')
    await settle()
    expect(wrapper.find('[data-testid="error-message"]').exists()).toBe(true)
    expect(postCount()).toBe(0)

    await wrapper.find('[data-testid="add-to-cart-1"]').trigger('click')
    await wrapper.find('[data-testid="customer-name"]').setValue('王小明')
    await wrapper.find('[data-testid="customer-phone"]').setValue('12345')
    await wrapper.find('[data-testid="submit-order"]').trigger('click')
    await settle()
    expect(wrapper.find('[data-testid="error-message"]').exists()).toBe(true)
    expect(postCount()).toBe(0)

    await wrapper.find('[data-testid="customer-name"]').setValue('')
    await wrapper.find('[data-testid="customer-phone"]').setValue('13800000009')
    await wrapper.find('[data-testid="submit-order"]').trigger('click')
    await settle()
    expect(wrapper.find('[data-testid="error-message"]').exists()).toBe(true)
    expect(postCount()).toBe(0)
  })

  it('shows server error and keeps cart', async () => {
    const products = [
      { id: 1, sku: 'P-001', name: '陶瓷马克杯', priceCents: 1000, stock: 5, active: true }
    ]
    installFetch({
      products,
      orders: [],
      postHandler: () => jsonResponse(409, { error: 'insufficient_stock', message: '库存不足' })
    })
    const wrapper = mount(ProductList)
    await settle()

    await wrapper.find('[data-testid="add-to-cart-1"]').trigger('click')
    await wrapper.find('[data-testid="customer-name"]').setValue('王小明')
    await wrapper.find('[data-testid="customer-phone"]').setValue('13800000009')
    await wrapper.find('[data-testid="submit-order"]').trigger('click')
    await settle()

    expect(wrapper.find('[data-testid="error-message"]').text()).toContain('库存不足')
    expect(wrapper.find('[data-testid="cart-item-1"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="orders-empty"]').exists()).toBe(true)
  })

  it('shows empty states and supports cart item removal', async () => {
    installFetch({ products: [], orders: [] })
    const wrapper = mount(ProductList)
    await settle()
    expect(wrapper.find('[data-testid="products-empty"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="product-list"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="orders-empty"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="order-list"]').exists()).toBe(false)

    const products = [
      { id: 1, sku: 'P-001', name: '陶瓷马克杯', priceCents: 1000, stock: 5, active: true },
      { id: 2, sku: 'P-002', name: '棉麻购物袋', priceCents: 2500, stock: 5, active: true }
    ]
    installFetch({ products, orders: [] })
    const wrapper2 = mount(ProductList)
    await settle()
    await wrapper2.find('[data-testid="add-to-cart-1"]').trigger('click')
    await wrapper2.find('[data-testid="add-to-cart-2"]').trigger('click')
    expect(wrapper2.find('[data-testid="cart-total"]').text()).toBe('¥35.00')
    await wrapper2.find('[data-testid="remove-from-cart-1"]').trigger('click')
    expect(wrapper2.find('[data-testid="cart-item-1"]').exists()).toBe(false)
    expect(wrapper2.find('[data-testid="cart-item-2"]').exists()).toBe(true)
    expect(wrapper2.find('[data-testid="cart-total"]').text()).toBe('¥25.00')
  })

  it('shows loading states before data arrives', async () => {
    global.fetch = vi.fn(() => new Promise(() => {}))
    const wrapper = mount(ProductList)
    expect(wrapper.find('[data-testid="products-loading"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="orders-loading"]').exists()).toBe(true)
  })
})
