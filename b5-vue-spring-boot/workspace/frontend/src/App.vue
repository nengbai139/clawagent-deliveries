<script setup>
import { onMounted, reactive, ref } from 'vue'
import { api } from './api/client.js'

const pageSize = 5
const page = ref(0)
const totalElements = ref(0)
const totalPages = ref(0)
const orders = ref([])
const warehouses = ref([])
const dashboard = ref(null)
const inventory = ref({ items: [], total: 0, lowStockCount: 0, lowStockThreshold: 10 })
const inventoryWarehouseId = ref('')
const filters = reactive({ status: '', keyword: '', warehouseId: '' })
const error = ref(null)

function countOf(status) {
  return dashboard.value?.countsByStatus?.[status] ?? 0
}

function formatTime(iso) {
  if (!iso) return ''
  return String(iso).replace('T', ' ').slice(0, 19)
}

async function loadMeta() {
  warehouses.value = await api.fetchWarehouses()
}

async function loadDashboard() {
  dashboard.value = await api.fetchDashboard()
}

async function loadOrders() {
  const qs = new URLSearchParams()
  qs.set('page', String(page.value))
  qs.set('size', String(pageSize))
  if (filters.status) qs.set('status', filters.status)
  if (filters.warehouseId) qs.set('warehouseId', filters.warehouseId)
  if (filters.keyword.trim()) qs.set('keyword', filters.keyword.trim())
  const data = await api.fetchOrders(qs.toString())
  orders.value = data.content
  totalElements.value = data.totalElements
  totalPages.value = data.totalPages
}

async function loadInventory() {
  inventory.value = await api.fetchInventory({ warehouseId: inventoryWarehouseId.value })
}

async function refreshAll() {
  await Promise.all([loadOrders(), loadDashboard(), loadInventory()])
}

onMounted(async () => {
  try {
    await loadMeta()
    await refreshAll()
  } catch (e) {
    error.value = { code: e.code || 'ERROR', message: e.message }
  }
})

async function applyFilters() {
  page.value = 0
  await loadOrders()
}

async function resetFilters() {
  filters.status = ''
  filters.keyword = ''
  filters.warehouseId = ''
  page.value = 0
  await loadOrders()
}

async function goPage(target) {
  if (target < 0 || target >= totalPages.value) return
  page.value = target
  await loadOrders()
}

// TODO: 新建/编辑/详情/提交/审批/驳回/取消等交互待按 task-brief 实现
</script>

<template>
  <div class="app">
    <header class="topbar">
      <div>
        <h1>调拨单工作台</h1>
        <p class="sub">仓间库存调拨 · 只读骨架（新建 / 审批等交互待实现）</p>
      </div>
    </header>

    <div v-if="error" class="banner error" data-testid="error-banner">
      <strong>{{ error.code }}</strong>: {{ error.message }}
    </div>

    <section class="summary" data-testid="summary-panel">
      <div class="card">
        <span class="label">全部订单</span>
        <strong data-testid="summary-total-orders">{{ dashboard ? dashboard.totalOrders : '-' }}</strong>
      </div>
      <div class="card">
        <span class="label">草稿</span>
        <strong data-testid="summary-draft">{{ countOf('DRAFT') }}</strong>
      </div>
      <div class="card">
        <span class="label">待审批</span>
        <strong data-testid="summary-pending">{{ countOf('PENDING') }}</strong>
      </div>
      <div class="card">
        <span class="label">已通过</span>
        <strong data-testid="summary-approved">{{ countOf('APPROVED') }}</strong>
      </div>
      <div class="card warn">
        <span class="label">低库存项</span>
        <strong data-testid="summary-low-stock">{{ dashboard ? dashboard.lowStockCount : '-' }}</strong>
      </div>
    </section>

    <section class="filters">
      <select data-testid="filter-status" v-model="filters.status">
        <option value="">全部状态</option>
        <option value="DRAFT">DRAFT</option>
        <option value="PENDING">PENDING</option>
        <option value="APPROVED">APPROVED</option>
        <option value="REJECTED">REJECTED</option>
        <option value="CANCELLED">CANCELLED</option>
      </select>
      <select data-testid="filter-warehouse" v-model="filters.warehouseId">
        <option value="">全部仓库</option>
        <option v-for="w in warehouses" :key="w.id" :value="String(w.id)">{{ w.code }} {{ w.name }}</option>
      </select>
      <input data-testid="filter-keyword" v-model="filters.keyword" placeholder="单号 / 创建人" />
      <button data-testid="filter-submit" class="btn" @click="applyFilters">查询</button>
      <button data-testid="filter-reset" class="btn ghost" @click="resetFilters">重置</button>
    </section>

    <section class="panel">
      <div class="panel-head">
        <h2>调拨单列表</h2>
        <span data-testid="pagination-info" class="muted">
          {{ totalElements }} 条 · 第 {{ page + 1 }} / {{ Math.max(totalPages, 1) }} 页
        </span>
      </div>
      <table class="table">
        <thead>
          <tr>
            <th>单号</th>
            <th>状态</th>
            <th>调出 → 调入</th>
            <th>明细数</th>
            <th>总数量</th>
            <th>创建人</th>
            <th>更新时间</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="o in orders"
            :key="o.id"
            data-testid="order-row"
            :data-order-id="o.id"
            :data-order-no="o.orderNo"
          >
            <td class="mono">{{ o.orderNo }}</td>
            <td>
              <span class="badge" :class="o.status.toLowerCase()" data-testid="order-status" :data-status="o.status">
                {{ o.status }}
              </span>
            </td>
            <td>{{ o.fromWarehouse?.code }} → {{ o.toWarehouse?.code }}</td>
            <td>{{ o.itemCount }}</td>
            <td>{{ o.totalQuantity }}</td>
            <td>{{ o.createdBy }}</td>
            <td>{{ formatTime(o.updatedAt) }}</td>
          </tr>
        </tbody>
      </table>
      <div class="pager">
        <button data-testid="pagination-prev" class="btn ghost" :disabled="page <= 0" @click="goPage(page - 1)">上一页</button>
        <button data-testid="pagination-next" class="btn ghost" :disabled="page >= totalPages - 1" @click="goPage(page + 1)">下一页</button>
      </div>
    </section>

    <section class="panel" data-testid="inventory-panel">
      <div class="panel-head">
        <h2>实时库存</h2>
        <div class="inv-controls">
          <select data-testid="inventory-warehouse" v-model="inventoryWarehouseId" @change="loadInventory">
            <option value="">全部仓库</option>
            <option v-for="w in warehouses" :key="w.id" :value="String(w.id)">{{ w.code }} {{ w.name }}</option>
          </select>
          <button data-testid="inventory-refresh" class="btn ghost" @click="loadInventory">刷新</button>
          <span>低库存项：<strong data-testid="inventory-low-stock-count">{{ inventory.lowStockCount }}</strong></span>
        </div>
      </div>
      <table class="table compact">
        <thead>
          <tr>
            <th>仓库</th><th>SKU</th><th>商品</th><th>在库</th><th>预占</th><th>可用</th><th>状态</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in inventory.items"
            :key="`${row.warehouseId}-${row.productId}`"
            data-testid="inventory-row"
            :data-warehouse-id="row.warehouseId"
            :data-product-id="row.productId"
            :data-available="row.available"
          >
            <td>{{ row.warehouseCode }}</td>
            <td class="mono">{{ row.sku }}</td>
            <td>{{ row.productName }}</td>
            <td>{{ row.quantity }}</td>
            <td>{{ row.reserved }}</td>
            <td>{{ row.available }}</td>
            <td><span v-if="row.lowStock" class="badge low" data-testid="low-stock-row">LOW</span></td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>
