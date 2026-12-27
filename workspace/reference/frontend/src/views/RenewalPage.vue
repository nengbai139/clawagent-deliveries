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

const memberId = ref(1)
const amountCents = ref(9900)
const member = ref(null)
const orders = ref([])
const message = ref({ kind: '', text: '' })
const submitting = ref(false)

async function loadHistory() {
  const res = await fetch(`/api/members/${Number(memberId.value)}/renewals`)
  const body = await res.json().catch(() => ({}))
  if (res.ok) {
    orders.value = body.orders || []
  }
}

async function loadMember() {
  message.value = { kind: '', text: '' }
  try {
    const res = await fetch(`/api/members/${Number(memberId.value)}`)
    const body = await res.json().catch(() => ({}))
    if (!res.ok) {
      member.value = null
      orders.value = []
      message.value = { kind: 'error', text: body.message || `查询失败（HTTP ${res.status}）` }
      return
    }
    member.value = body
    await loadHistory()
  } catch (e) {
    message.value = { kind: 'error', text: `请求失败：${e.message}` }
  }
}

async function renew() {
  submitting.value = true
  message.value = { kind: '', text: '' }
  try {
    const res = await fetch('/api/renewals', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        memberId: Number(memberId.value),
        amountCents: Number(amountCents.value),
        expectedVersion: member.value ? member.value.version : null,
      }),
    })
    const body = await res.json().catch(() => ({}))
    if (!res.ok) {
      const fallback = res.status === 409 ? '会员信息已更新，请刷新后重试' : `续费失败（HTTP ${res.status}）`
      message.value = { kind: 'error', text: body.message || fallback }
      return
    }
    message.value = { kind: 'success', text: `续费成功，订单号 ${body.orderNo}` }
    if (member.value) {
      member.value = {
        ...member.value,
        expiresAt: body.expiresAtAfter,
        version: body.memberVersion,
        orderCount: (member.value.orderCount ?? 0) + 1,
        renewalCount: (member.value.renewalCount ?? 0) + 1,
      }
    }
    await loadHistory()
  } catch (e) {
    message.value = { kind: 'error', text: `请求失败：${e.message}` }
  } finally {
    submitting.value = false
  }
}

onMounted(loadMember)
</script>
