<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { fetchProducts, type Product } from './api/order'
import OrderPanel from './components/OrderPanel.vue'

const products = ref<Product[]>([])
const selectedId = ref<number | null>(null)
const loading = ref(true)
const error = ref('')

const selectedProduct = computed(
  () => products.value.find((p) => p.id === selectedId.value) ?? null
)

async function loadProducts() {
  loading.value = true
  error.value = ''
  try {
    products.value = await fetchProducts()
  } catch (e: any) {
    error.value = e?.message ?? '加载商品失败'
  } finally {
    loading.value = false
  }
}

function applyOptimisticDeduct(productId: number, quantity: number) {
  const target = products.value.find((p) => p.id === productId)
  if (target) {
    target.stock = target.stock - quantity
  }
}

onMounted(loadProducts)
</script>

<template>
  <main class="page">
    <h1>B5 订单中心</h1>
    <p v-if="loading" data-testid="loading">加载中…</p>
    <p v-else-if="error" data-testid="load-error">{{ error }}</p>
    <table v-else class="product-table">
      <thead>
        <tr>
          <th>商品</th>
          <th>SKU</th>
          <th>单价（元）</th>
          <th>库存</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="p in products" :key="p.id" :data-testid="`product-row-${p.id}`">
          <td>{{ p.name }}</td>
          <td>{{ p.sku }}</td>
          <td>{{ (p.priceCents / 100).toFixed(2) }}</td>
          <td :data-testid="`stock-${p.id}`">{{ p.stock }}</td>
          <td>
            <button type="button" :data-testid="`select-${p.id}`" @click="selectedId = p.id">
              选择下单
            </button>
          </td>
        </tr>
      </tbody>
    </table>
    <OrderPanel
      v-if="selectedProduct"
      :product="selectedProduct"
      @deduct="applyOptimisticDeduct"
    />
  </main>
</template>
