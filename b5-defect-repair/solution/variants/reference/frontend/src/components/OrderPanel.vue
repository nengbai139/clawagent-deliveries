<script setup lang="ts">
import { ref } from 'vue'
import { createOrder, type Product } from '../api/order'

const props = defineProps<{ product: Product }>()
const emit = defineEmits<{
  (e: 'stock-sync', productId: number, stock: number): void
}>()

const quantity = ref<number | string>(1)
const message = ref('')
const messageKind = ref<'idle' | 'success' | 'error'>('idle')
const submitting = ref(false)

async function submit() {
  if (submitting.value) {
    return
  }
  const qty = Number(quantity.value)
  if (!Number.isInteger(qty) || qty < 1 || qty > 999) {
    message.value = '数量必须为 1-999 的整数'
    messageKind.value = 'error'
    return
  }
  submitting.value = true
  message.value = ''
  messageKind.value = 'idle'
  try {
    // 不再乐观更新：等后端返回后以权威库存 stockAfter 覆盖页面展示
    const result = await createOrder({ productId: props.product.id, quantity: qty })
    if (typeof result.stockAfter === 'number') {
      emit('stock-sync', props.product.id, result.stockAfter)
    }
    message.value = `下单成功：${result.orderNo ?? ''}`
    messageKind.value = 'success'
  } catch (e: any) {
    if (typeof e?.stockAfter === 'number') {
      emit('stock-sync', props.product.id, e.stockAfter)
    }
    message.value = e?.message || '下单失败'
    messageKind.value = 'error'
  } finally {
    submitting.value = false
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
    <button type="button" data-testid="submit-btn" :disabled="submitting" @click="submit">
      {{ submitting ? '提交中…' : '提交订单' }}
    </button>
    <p data-testid="order-message" :data-kind="messageKind">{{ message }}</p>
  </section>
</template>
