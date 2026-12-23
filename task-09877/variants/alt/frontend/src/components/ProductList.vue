<template>
  <div class="alt-shop">
    <section class="catalog">
      <h2>商品</h2>
      <p v-if="state.productsLoading" data-testid="products-loading">加载中...</p>
      <p v-else-if="state.products.length === 0" data-testid="products-empty">暂无商品</p>
      <ul v-else data-testid="product-list">
        <li v-for="product in state.products" :key="product.id" :data-testid="`product-item-${product.id}`">
          <strong>{{ product.name }}</strong>
          <em>{{ price(product.priceCents) }}</em>
          <small>库存 {{ product.stock }}</small>
          <input
            type="number"
            min="1"
            max="99"
            :value="state.drafts[product.id]"
            :data-testid="`qty-input-${product.id}`"
            @input="state.drafts[product.id] = Number($event.target.value)"
          />
          <button
            type="button"
            :data-testid="`add-to-cart-${product.id}`"
            :disabled="product.stock <= 0"
            @click="add(product)"
          >加入购物车</button>
        </li>
      </ul>
    </section>

    <section class="checkout">
      <h2>购物车</h2>
      <p v-if="state.cart.length === 0" data-testid="cart-empty">购物车为空</p>
      <ul v-else data-testid="cart-list">
        <li v-for="line in state.cart" :key="line.productId" :data-testid="`cart-item-${line.productId}`">
          <span>{{ line.productName }} × {{ line.quantity }}</span>
          <span :data-testid="`cart-line-total-${line.productId}`">{{ price(line.unitPriceCents * line.quantity) }}</span>
          <button type="button" :data-testid="`remove-from-cart-${line.productId}`" @click="remove(line.productId)">移除</button>
        </li>
      </ul>
      <p>合计：<span data-testid="cart-total">{{ price(cartTotal) }}</span></p>
      <input v-model.trim="state.customerName" placeholder="姓名" data-testid="customer-name" />
      <input v-model.trim="state.customerPhone" placeholder="手机号" data-testid="customer-phone" />
      <button type="button" :disabled="state.submitting" data-testid="submit-order" @click="checkout">提交订单</button>
      <p v-if="state.error" data-testid="error-message" role="alert">{{ state.error }}</p>
      <p v-if="state.success" data-testid="success-message">{{ state.success }}</p>
    </section>

    <section class="history">
      <h2>订单</h2>
      <p v-if="state.ordersLoading" data-testid="orders-loading">加载中...</p>
      <p v-else-if="state.orders.length === 0" data-testid="orders-empty">暂无订单</p>
      <ul v-else data-testid="order-list">
        <li v-for="order in state.orders" :key="order.id" :data-testid="`order-row-${order.orderNo}`">
          <header>
            <span>{{ order.orderNo }}</span>
            <span>{{ order.customerName }}</span>
            <span data-testid="order-status">{{ order.status }}</span>
          </header>
          <ul>
            <li
              v-for="line in order.items"
              :key="line.id"
              :data-testid="`order-item-${order.orderNo}-${line.productId}`"
            >{{ line.productName }} × {{ line.quantity }} = {{ price(line.lineTotalCents) }}</li>
          </ul>
          <footer :data-testid="`order-total-${order.orderNo}`">{{ price(order.totalCents) }}</footer>
        </li>
      </ul>
    </section>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive } from 'vue'

const state = reactive({
  products: [],
  orders: [],
  productsLoading: true,
  ordersLoading: true,
  drafts: {},
  cart: [],
  customerName: '',
  customerPhone: '',
  submitting: false,
  error: '',
  success: ''
})

const cartTotal = computed(() =>
  state.cart.reduce((acc, line) => acc + line.unitPriceCents * line.quantity, 0)
)

function price(cents) {
  return `¥${(Number(cents || 0) / 100).toFixed(2)}`
}

async function fetchJson(url, options) {
  const response = await fetch(url, options)
  let body = null
  try {
    body = await response.json()
  } catch (e) {
    body = null
  }
  if (!response.ok) {
    const error = new Error((body && body.message) || `HTTP ${response.status}`)
    error.status = response.status
    error.body = body
    throw error
  }
  return body
}

async function refreshProducts() {
  state.productsLoading = true
  try {
    const data = await fetchJson('/api/products')
    state.products = Array.isArray(data) ? data : []
    state.products.forEach((product) => {
      if (state.drafts[product.id] == null) state.drafts[product.id] = 1
    })
  } catch (e) {
    state.products = []
    state.error = '加载商品失败'
  } finally {
    state.productsLoading = false
  }
}

async function refreshOrders() {
  state.ordersLoading = true
  try {
    const data = await fetchJson('/api/orders')
    state.orders = Array.isArray(data) ? data : []
  } catch (e) {
    state.orders = []
    state.error = '加载订单失败'
  } finally {
    state.ordersLoading = false
  }
}

function add(product) {
  if (!product || product.stock <= 0) return
  let quantity = parseInt(state.drafts[product.id], 10)
  if (Number.isNaN(quantity) || quantity < 1) quantity = 1
  if (quantity > 99) quantity = 99
  const existing = state.cart.find((line) => line.productId === product.id)
  if (existing) {
    existing.quantity = Math.min(99, existing.quantity + quantity)
    return
  }
  state.cart.push({
    productId: product.id,
    productName: product.name,
    unitPriceCents: product.priceCents,
    quantity
  })
}

function remove(productId) {
  state.cart = state.cart.filter((line) => line.productId !== productId)
}

async function checkout() {
  state.error = ''
  state.success = ''
  if (state.cart.length === 0) {
    state.error = '购物车为空'
    return
  }
  if (!state.customerName) {
    state.error = '请填写姓名'
    return
  }
  if (!/^1[3-9]\d{9}$/.test(state.customerPhone)) {
    state.error = '手机号格式不正确'
    return
  }
  state.submitting = true
  try {
    const created = await fetchJson('/api/orders', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        customerName: state.customerName,
        customerPhone: state.customerPhone,
        items: state.cart.map((line) => ({ productId: line.productId, quantity: line.quantity }))
      })
    })
    if (created) {
      state.orders.push(created)
      state.success = `下单成功 ${created.orderNo}`
    }
    state.cart = []
  } catch (e) {
    state.error = e.message || '下单失败'
  } finally {
    state.submitting = false
  }
}

onMounted(() => {
  refreshProducts()
  refreshOrders()
})
</script>
