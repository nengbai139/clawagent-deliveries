<template>
  <div class="legacy-shop">
    <section>
      <h2>商品</h2>
      <ul>
        <li v-for="p in products" :key="p.id">
          {{ p.name }}（￥{{ (p.priceCents / 100).toFixed(2) }}，库存 {{ p.stock }}）
        </li>
      </ul>
    </section>

    <section>
      <h2>下单（遗留版：一次只能买一个商品）</h2>
      <select v-model.number="form.productId">
        <option :value="null">请选择商品</option>
        <option v-for="p in products" :key="p.id" :value="p.id">{{ p.name }}</option>
      </select>
      <input v-model.number="form.quantity" type="number" min="1" />
      <input v-model="form.customerName" placeholder="姓名" />
      <input v-model="form.customerPhone" placeholder="手机号" />
      <button type="button" @click="submit">提交订单</button>
      <p v-if="message">{{ message }}</p>
    </section>

    <section>
      <h2>订单</h2>
      <ul>
        <li v-for="o in orders" :key="o.id">
          {{ o.orderNo }} · {{ o.customerName }} · {{ o.productName }} × {{ o.quantity }} ·
          ￥{{ (o.totalCents / 100).toFixed(2) }} · {{ o.status }}
        </li>
      </ul>
    </section>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'

const products = ref([])
const orders = ref([])
const message = ref('')
const form = reactive({
  productId: null,
  quantity: 1,
  customerName: '',
  customerPhone: ''
})

async function loadAll() {
  try {
    const [pRes, oRes] = await Promise.all([fetch('/api/products'), fetch('/api/orders')])
    products.value = await pRes.json()
    orders.value = await oRes.json()
  } catch (e) {
    message.value = String(e)
  }
}

async function submit() {
  message.value = ''
  const res = await fetch('/api/orders', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...form })
  })
  if (!res.ok) {
    message.value = '下单失败'
    return
  }
  message.value = '下单成功'
  await loadAll()
}

onMounted(loadAll)
</script>
