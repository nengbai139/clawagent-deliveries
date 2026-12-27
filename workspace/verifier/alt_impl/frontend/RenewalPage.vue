<template>
  <main class="renewal-page">
    <h1>会员续费</h1>

    <section class="form">
      <label>
        会员 ID
        <input data-testid="member-id" v-model="memberId" type="number" min="1" />
      </label>
      <button data-testid="load-member" type="button" @click="loadMember">查询会员</button>
      <label>
        续费金额（分）
        <input data-testid="amount-cents" v-model="amountCents" type="number" />
      </label>
      <button data-testid="renew-button" type="button" :disabled="submitting" @click="renew">
        {{ submitting ? '提交中…' : '续费' }}
      </button>
    </section>

    <section v-if="member" class="member-card" data-testid="member-info">
      <div>会员：<span data-testid="member-name">{{ member.name }}</span></div>
      <div>状态：<span data-testid="member-status">{{ member.status }}</span></div>
      <div>到期时间：<span data-testid="member-expires">{{ member.expiresAt }}</span></div>
      <div>版本：<span data-testid="member-version">{{ member.version }}</span></div>
    </section>

    <p v-if="message.text" data-testid="message" :data-kind="message.kind">{{ message.text }}</p>

    <section class="history">
      <h2>续费记录</h2>
      <ul data-testid="history-list">
        <li v-for="order in orders" :key="order.orderNo" data-testid="history-item">
          {{ order.orderNo }} · {{ order.amountCents }} 分 · {{ order.expiresAtBefore }} →
          {{ order.expiresAtAfter }}
        </li>
      </ul>
    </section>
  </main>
</template>

<script setup>
import { onMounted, ref } from 'vue'

const STATUS_HINT = {
  404: '会员不存在',
  409: '会员信息已更新，请刷新后重试',
  422: '续费参数不合法',
}

const memberId = ref(1)
const amountCents = ref(9900)
const member = ref(null)
const orders = ref([])
const message = ref({ kind: '', text: '' })
const submitting = ref(false)

async function callApi(url, options) {
  const response = await fetch(url, options)
  let body = {}
  try {
    body = await response.json()
  } catch {
    body = {}
  }
  return { response, body }
}

async function refreshHistory() {
  const { response, body } = await callApi(`/api/members/${Number(memberId.value)}/renewals`)
  if (response.ok) {
    orders.value = body.orders || []
  }
}

async function loadMember() {
  message.value = { kind: '', text: '' }
  try {
    const { response, body } = await callApi(`/api/members/${Number(memberId.value)}`)
    if (!response.ok) {
      member.value = null
      orders.value = []
      message.value = { kind: 'error', text: body.message || `查询失败（HTTP ${response.status}）` }
      return
    }
    member.value = body
    await refreshHistory()
  } catch (error) {
    message.value = { kind: 'error', text: `请求失败：${error.message}` }
  }
}

async function renew() {
  submitting.value = true
  message.value = { kind: '', text: '' }
  try {
    const { response, body } = await callApi('/api/renewals', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        memberId: Number(memberId.value),
        amountCents: Number(amountCents.value),
        expectedVersion: member.value ? member.value.version : null,
      }),
    })
    if (!response.ok) {
      const hint = STATUS_HINT[response.status] || `续费失败（HTTP ${response.status}）`
      message.value = { kind: 'error', text: body.message || hint }
      return
    }
    message.value = { kind: 'success', text: `续费成功，订单号 ${body.orderNo}` }
    if (member.value) {
      member.value.expiresAt = body.expiresAtAfter
      member.value.version = body.memberVersion
      member.value.orderCount = (member.value.orderCount || 0) + 1
      member.value.renewalCount = (member.value.renewalCount || 0) + 1
    }
    await refreshHistory()
  } catch (error) {
    message.value = { kind: 'error', text: `请求失败：${error.message}` }
  } finally {
    submitting.value = false
  }
}

onMounted(loadMember)
</script>
