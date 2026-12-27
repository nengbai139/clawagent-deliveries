<template>
  <main class="page">
    <header class="page-header">
      <div>
        <h1>会籍状态流转与操作审计</h1>
        <p class="subtitle">会员管理 · 会籍列表、状态流转与操作日志联动</p>
      </div>
      <button class="ghost" :disabled="loading" @click="refreshAll">刷新</button>
    </header>

    <p v-if="notice" class="notice success" data-test="success-message">{{ notice }}</p>
    <p v-if="errorMessage" class="notice error" data-test="error-message">{{ errorMessage }}</p>

    <section class="panel">
      <div class="panel-head">
        <h2>会籍列表</h2>
        <div class="filters">
          <select v-model="statusFilter" @change="loadRecords">
            <option value="">全部状态</option>
            <option v-for="s in statusOptions" :key="s" :value="s">
              {{ statusLabel(s) }}（{{ s }}）
            </option>
          </select>
          <input
            v-model.trim="keyword"
            placeholder="按会员编号/姓名搜索"
            @keyup.enter="loadRecords"
          />
          <button :disabled="loading" @click="loadRecords">查询</button>
        </div>
      </div>

      <table>
        <thead>
          <tr>
            <th>编号</th>
            <th>姓名</th>
            <th>等级</th>
            <th>状态</th>
            <th>更新时间</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in records"
            :key="row.id"
            :class="{ selected: selected && selected.id === row.id }"
            @click="selectRecord(row)"
          >
            <td>{{ row.memberNo }}</td>
            <td>{{ row.memberName }}</td>
            <td>{{ row.level }}</td>
            <td>
              <span class="badge" :class="row.status.toLowerCase()">
                {{ statusLabel(row.status) }}（{{ row.status }}）
              </span>
            </td>
            <td>{{ row.updatedAt }}</td>
            <td>
              <button class="ghost" @click.stop="selectRecord(row)">查看日志</button>
            </td>
          </tr>
          <tr v-if="!records.length">
            <td colspan="6" class="empty">暂无会籍数据</td>
          </tr>
        </tbody>
      </table>
    </section>

    <section v-if="selected" class="grid">
      <div class="panel">
        <div class="panel-head">
          <h2>状态流转 · {{ selected.memberNo }}</h2>
        </div>
        <form class="form" @submit.prevent="handleTransition">
          <label>
            当前状态
            <input :value="`${statusLabel(selected.status)}（${selected.status}）`" disabled />
          </label>
          <label>
            目标状态
            <select v-model="form.toStatus" :disabled="!targets.length" data-test="to-status">
              <option value="" disabled>请选择目标状态</option>
              <option v-for="t in targets" :key="t" :value="t">
                {{ statusLabel(t) }}（{{ t }}）
              </option>
            </select>
          </label>
          <label>
            操作人
            <input
              v-model.trim="form.operator"
              maxlength="64"
              placeholder="如 ops-001"
              data-test="operator"
            />
          </label>
          <label>
            备注
            <textarea
              v-model.trim="form.remark"
              maxlength="255"
              rows="2"
              placeholder="可选，最多 255 字"
            />
          </label>
          <button
            type="submit"
            :disabled="submitting || !form.toStatus || !form.operator"
            data-test="submit-transition"
          >
            {{ submitting ? '提交中...' : '提交流转' }}
          </button>
          <p v-if="!targets.length" class="hint">当前状态为终态，无法继续流转。</p>
        </form>
      </div>

      <div class="panel">
        <div class="panel-head">
          <h2>操作日志</h2>
          <span class="count">{{ logs.length }} 条</span>
        </div>
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th>变更</th>
              <th>操作人</th>
              <th>备注</th>
              <th>时间</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="log in logs" :key="log.id">
              <td>{{ log.id }}</td>
              <td>{{ log.fromStatus }} → {{ log.toStatus }}</td>
              <td>{{ log.operator }}</td>
              <td>{{ log.remark || '—' }}</td>
              <td>{{ log.createdAt }}</td>
            </tr>
            <tr v-if="!logs.length">
              <td colspan="5" class="empty">暂无操作日志</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </main>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { listLogs, listRecords, submitTransition } from '../api/membership'
import { createRequestId, formatApiError, statusLabel, targetsFor } from '../utils/membership'

const statusOptions = ['ACTIVE', 'FROZEN', 'CANCELLED']

const records = ref([])
const logs = ref([])
const selected = ref(null)
const statusFilter = ref('')
const keyword = ref('')
const loading = ref(false)
const submitting = ref(false)
const errorMessage = ref('')
const notice = ref('')

const form = reactive({
  toStatus: '',
  operator: '',
  remark: ''
})

const targets = computed(() => (selected.value ? targetsFor(selected.value.status) : []))

function syncSelection() {
  if (!selected.value) return
  const fresh = records.value.find((row) => row.id === selected.value.id)
  if (fresh) {
    selected.value = fresh
    if (form.toStatus && !targetsFor(fresh.status).includes(form.toStatus)) {
      form.toStatus = ''
    }
  }
}

async function loadRecords() {
  loading.value = true
  errorMessage.value = ''
  try {
    records.value = await listRecords({
      status: statusFilter.value || undefined,
      keyword: keyword.value || undefined
    })
    syncSelection()
  } catch (err) {
    errorMessage.value = formatApiError(err)
  } finally {
    loading.value = false
  }
}

async function loadLogs() {
  if (!selected.value) return
  errorMessage.value = ''
  try {
    logs.value = await listLogs(selected.value.id)
  } catch (err) {
    errorMessage.value = formatApiError(err)
  }
}

async function refreshAll() {
  notice.value = ''
  await loadRecords()
  await loadLogs()
}

async function selectRecord(row) {
  selected.value = row
  form.toStatus = ''
  notice.value = ''
  await loadLogs()
}

async function handleTransition() {
  if (!selected.value) return
  if (!form.toStatus || !form.operator) {
    errorMessage.value = '请填写目标状态与操作人'
    return
  }
  submitting.value = true
  notice.value = ''
  errorMessage.value = ''
  try {
    const result = await submitTransition({
      membershipId: selected.value.id,
      fromStatus: selected.value.status,
      toStatus: form.toStatus,
      operator: form.operator,
      remark: form.remark || null,
      requestId: createRequestId()
    })
    notice.value = result.idempotent
      ? `请求已处理（幂等重放），当前状态：${result.status}`
      : `流转成功：${result.fromStatus} → ${result.toStatus}（日志 #${result.logId}）`
    form.toStatus = ''
    form.remark = ''
    await loadRecords()
    await loadLogs()
  } catch (err) {
    errorMessage.value = formatApiError(err)
  } finally {
    submitting.value = false
  }
}

onMounted(refreshAll)
</script>
