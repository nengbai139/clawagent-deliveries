<script setup lang="ts">
import { ref } from 'vue'
import { createOrder, type Product } from '../api/order'

const props = defineProps<{ product: Product }>()
const emit = defineEmits<{
  (e: 'refresh'): void
}>()

const quantity = ref<number | string>(1)
const message = ref('')
const messageKind = ref<'idle' | 'success' | 'error'>('idle')
const inFlight = ref(false)

async function submit() {
  if (inFlight.value) {
    return
  }
  const qty = Number(quantity.value)
  if (!Number.isInteger(qty) || qty < 1 || qty > 999) {
    message.value = '数量必须为 1-999 的整数'
    messageKind.value = 'error'
    return
  }
  inFlight.value = true
  message.value = ''
  messageKind.value = 'idle'
  try {
    const result = await createOrder({ productId: props.product.id, quantity: qty })
    message.value = `下单成功：${result.orderNo ?? ''}`
    messageKind.value = 'success'
  } catch (e: any) {
    message.value = e?.message || '下单失败'
    messageKind.value = 'error'
  } finally {
    inFlight.value = false
    // 无论成功失败都重新拉取商品列表，页面库存以服务端为准
    emit('refresh')
  }
}
</script>

<template>
  <section class="order-panel" data-testid="order-panel">
    <h2>下单</h2>
    <p data-testid="panel-product">
      {{ product.name }}（SKU {{ product.sku }}，单价 {{ (product.priceCents / 100).toFixed(2) }} 元）
    </p>
    <label>
      数量
      <input data-testid="qty-input" type="number" min="1" v-model="quantity" />
    </label>
    <button type="button" data-testid="submit-btn" @click="submit">
      {{ inFlight ? '提交中…' : '提交订单' }}
    </button>
    <p data-testid="order-message" :data-kind="messageKind">{{ message }}</p>
  </section>
</template>
