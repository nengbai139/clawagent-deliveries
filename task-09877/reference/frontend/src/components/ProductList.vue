<template>
  <div class="product-list">
    <section>
      <h2>商品</h2>
      <div v-if="productsLoading" data-testid="products-loading">加载中...</div>
      <div v-else-if="products.length === 0" data-testid="products-empty">暂无商品</div>
      <ul v-else data-testid="product-list">
        <li v-for="p in products" :key="p.id" :data-testid="`product-item-${p.id}`">
          <span class="product-name">{{ p.name }}</span>
          <span class="product-price">{{ formatPrice(p.priceCents) }}</span>
          <span class="product-stock">库存 {{ p.stock }}</span>
          <input
            type="number"
            min="1"
            max="99"
            v-model.number="qtyDraft[p.id]"
            :data-testid="`qty-input-${p.id}`"
          />
          <button
            type="button"
            :disabled="p.stock <= 0"
            :data-testid="`add-to-cart-${p.id}`"
            @click="addToCart(p)"
          >加入购物车</button>
        </li>
      </ul>
    </section>

    <section>
      <h2>购物车</h2>
      <div v-if="cart.length === 0" data-testid="cart-empty">购物车为空</div>
      <ul v-else data-testid="cart-list">
        <li v-for="item in cart" :key="item.productId" :data-testid="`cart-item-${item.productId}`">
          <span>{{ item.productName }}</span>
          <input
            type="number"
            min="1"
            max="99"
            v-model.number="item.quantity"
            :data-testid="`cart-qty-${item.productId}`"
            @change="normalizeQty(item)"
          />
          <span :data-testid="`cart-line-total-${item.productId}`">{{ formatPrice(item.unitPriceCents * item.quantity) }}</span>
          <button type="button" :data-testid="`remove-from-cart-${item.productId}`" @click="removeFromCart(item.productId)">移除</button>
        </li>
      </ul>
      <div>合计：<span data-testid="cart-total">{{ formatPrice(cartTotalCents) }}</span></div>
      <input v-model.trim="customerName" placeholder="姓名" data-testid="customer-name" />
      <input v-model.trim="customerPhone" placeholder="手机号" data-testid="customer-phone" />
      <button type="button" :disabled="submitting" data-testid="submit-order" @click="submitOrder">提交订单</button>
      <div v-if="errorMessage" data-testid="error-message" role="alert">{{ errorMessage }}</div>
      <div v-if="successMessage" data-testid="success-message">{{ successMessage }}</div>
    </section>

    <section>
      <h2>订单</h2>
      <div v-if="ordersLoading" data-testid="orders-loading">加载中...</div>
      <div v-else-if="orders.length === 0" data-testid="orders-empty">暂无订单</div>
      <ul v-else data-testid="order-list">
        <li v-for="o in orders" :key="o.id" :data-testid="`order-row-${o.orderNo}`">
          <span>{{ o.orderNo }}</span>
          <span>{{ o.customerName }}</span>
          <span data-testid="order-status">{{ o.status }}</span>
          <ul>
            <li
              v-for="it in o.items"
              :key="it.id"
              :data-testid="`order-item-${o.orderNo}-${it.productId}`"
            >{{ it.productName }} × {{ it.quantity }} = {{ formatPrice(it.lineTotalCents) }}</li>
          </ul>
          <span :data-testid="`order-total-${o.orderNo}`">{{ formatPrice(o.totalCents) }}</span>
        </li>
      </ul>
    </section>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'

const products = ref([])
const orders = ref([])
const productsLoading = ref(true)
const ordersLoading = ref(true)
const cart = ref([])
const qtyDraft = reactive({})
const customerName = ref('')
const customerPhone = ref('')
const errorMessage = ref('')
const successMessage = ref('')
const submitting = ref(false)

const cartTotalCents = computed(() =>
  cart.value.reduce((sum, item) => sum + item.unitPriceCents * item.quantity, 0)
)

function formatPrice(cents) {
  return `¥${(Number(cents || 0) / 100).toFixed(2)}`
}

function normalizeQty(item) {
  let qty = parseInt(item.quantity, 10)
  if (Number.isNaN(qty) || qty < 1) qty = 1
  if (qty > 99) qty = 99
  item.quantity = qty
}

function addToCart(product) {
  if (!product || product.stock <= 0) return
  let qty = parseInt(qtyDraft[product.id], 10)
  if (Number.isNaN(qty) || qty < 1) qty = 1
  if (qty > 99) qty = 99
  const existing = cart.value.find((item) => item.productId === product.id)
  if (existing) {
    existing.quantity = Math.min(99, existing.quantity + qty)
    return
  }
  cart.value.push({
    productId: product.id,
    productName: product.name,
    unitPriceCents: product.priceCents,
    quantity: qty
  })
}

function removeFromCart(productId) {
  cart.value = cart.value.filter((item) => item.productId !== productId)
}

async function loadProducts() {
  productsLoading.value = true
  try {
    const res = await fetch('/api/products')
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const data = await res.json()
    products.value = Array.isArray(data) ? data : []
    for (const p of products.value) {
      if (qtyDraft[p.id] == null) qtyDraft[p.id] = 1
    }
  } catch (e) {
    products.value = []
    errorMessage.value = '加载商品失败'
  } finally {
    productsLoading.value = false
  }
}

async function loadOrders() {
  ordersLoading.value = true
  try {
    const res = await fetch('/api/orders')
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const data = await res.json()
    orders.value = Array.isArray(data) ? data : []
  } catch (e) {
    orders.value = []
    errorMessage.value = '加载订单失败'
  } finally {
    ordersLoading.value = false
  }
}

async function submitOrder() {
  errorMessage.value = ''
  successMessage.value = ''
  if (cart.value.length === 0) {
    errorMessage.value = '请先选择商品'
    return
  }
  if (!customerName.value) {
    errorMessage.value = '请填写姓名'
    return
  }
  if (!/^1[3-9]\d{9}$/.test(customerPhone.value)) {
    errorMessage.value = '请填写正确的手机号'
    return
  }
  submitting.value = true
  try {
    const res = await fetch('/api/orders', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        customerName: customerName.value,
        customerPhone: customerPhone.value,
        items: cart.value.map((item) => ({
          productId: item.productId,
          quantity: item.quantity
        }))
      })
    })
    let body = null
    try {
      body = await res.json()
    } catch (e) {
      body = null
    }
    if (!res.ok) {
      errorMessage.value = body && body.message ? body.message : `下单失败 (HTTP ${res.status})`
      return
    }
    if (body) {
      orders.value = [...orders.value, body]
      successMessage.value = `下单成功：${body.orderNo}`
    }
    cart.value = []
  } catch (e) {
    errorMessage.value = '网络错误，请稍后重试'
  } finally {
    submitting.value = false
  }
}

onMounted(() => {
  loadProducts()
  loadOrders()
})
</script>
