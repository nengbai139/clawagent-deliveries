<script setup lang="ts">
import { ref } from 'vue'
import { createOrder, type Product } from '../api/order'

const props = defineProps<{ product: Product }>()
const emit = defineEmits<{
  (e: 'deduct', productId: number, quantity: number): void
}>()

const quantity = ref<number | string>(1)
const message = ref('')
const messageKind = ref<'idle' | 'success' | 'error'>('idle')

async function submit() {
  const qty = Number(quantity.value)
  if (!Number.isFinite(qty)) {
    message.value = '请输入有效的数量'
    messageKind.value = 'error'
    return
  }
  message.value = ''
  messageKind.value = 'idle'

  // 乐观更新：不等后端返回，先在页面上扣减库存
  emit('deduct', props.product.id, qty)

  try {
    const result = await createOrder({ productId: props.product.id, quantity: qty })
    message.value = `下单成功：${result.orderNo ?? ''}`
    messageKind.value = 'success'
  } catch (e: any) {
    message.value = e?.message || '下单失败'
    messageKind.value = 'error'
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
    <button type="button" data-testid="submit-btn" @click="submit">提交订单</button>
    <p data-testid="order-message" :data-kind="messageKind">{{ message }}</p>
  </section>
</template>
