<script setup lang="ts">
import { ref } from 'vue'
import { createOrder, type Product } from '../api/order'

const props = defineProps<{ product: Product }>()
const emit = defineEmits<{
  (e: 'update-stock', productId: number, stock: number): void
}>()

const quantity = ref<number | string>(1)
const state = ref<{ submitting: boolean; message: string; kind: 'idle' | 'success' | 'error' }>({
  submitting: false,
  message: '',
  kind: 'idle'
})

async function submit() {
  if (state.value.submitting) {
    return
  }
  const qty = Number(quantity.value)
  if (!Number.isInteger(qty) || qty < 1 || qty > 999) {
    state.value = { submitting: false, message: '数量必须为 1-999 的整数', kind: 'error' }
    return
  }
  state.value = { submitting: true, message: '', kind: 'idle' }
  try {
    const result = await createOrder({ productId: props.product.id, quantity: qty })
    if (typeof result.stockAfter === 'number') {
      emit('update-stock', props.product.id, result.stockAfter)
    }
    state.value = { submitting: false, message: `下单成功：${result.orderNo ?? ''}`, kind: 'success' }
  } catch (e: any) {
    if (typeof e?.stockAfter === 'number') {
      emit('update-stock', props.product.id, e.stockAfter)
    }
    state.value = { submitting: false, message: e?.message || '下单失败', kind: 'error' }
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
    <button type="button" data-testid="submit-btn" :disabled="state.submitting" @click="submit">
      {{ state.submitting ? '提交中…' : '提交订单' }}
    </button>
    <p data-testid="order-message" :data-kind="state.kind">{{ state.message }}</p>
  </section>
</template>
