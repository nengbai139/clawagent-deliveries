<script setup>
// Alternative frontend implementation: single component, div-based layout,
// inline fetch calls and a single reactive board state. Same UI contract
// (data-testid attributes) as the reference solution.
import { onMounted, reactive, ref } from 'vue'

const baseUrl = () => globalThis.__API_BASE_URL__ || import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:18181'

async function call(method, path, payload) {
  const opts = { method, headers: { Accept: 'application/json' } }
  if (payload !== undefined) {
    opts.headers['Content-Type'] = 'application/json'
    opts.body = JSON.stringify(payload)
  }
  const response = await fetch(baseUrl() + path, opts)
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const error = new Error((data && data.message) || `HTTP ${response.status}`)
    error.code = (data && data.code) || 'HTTP_ERROR'
    error.details = (data && data.details) || []
    throw error
  }
  return data
}

const statuses = ['DRAFT', 'PENDING', 'APPROVED', 'REJECTED', 'CANCELLED']

const board = reactive({
  page: 0,
  totalElements: 0,
  totalPages: 0,
  rows: [],
  dash: null,
  warehouses: [],
  products: [],
  inventory: { items: [], lowStockCount: 0 },
  inventoryWarehouse: '',
  filter: { status: '', warehouseId: '', keyword: '' }
})

const active = ref(null)
const banner = ref(null)
const editor = ref(null)
const editForm = reactive({
  from: '',
  to: '',
  createdBy: '',
  version: null,
  lines: []
})
const editorError = ref(null)
const busy = ref(false)
const approverName = ref('')
const rejectNote = ref('')

function fail(error) {
  banner.value = { code: error.code || 'ERROR', message: error.message || String(error), details: error.details || [] }
}

function statusCount(status) {
  return board.dash ? board.dash.countsByStatus[status] : 0
}

function stamp(value) {
  return value ? String(value).substring(0, 19).replace('T', ' ') : ''
}

async function fetchOrders() {
  const params = new URLSearchParams({ page: String(board.page), size: '5' })
  if (board.filter.status) params.set('status', board.filter.status)
  if (board.filter.warehouseId) params.set('warehouseId', board.filter.warehouseId)
  if (board.filter.keyword.trim()) params.set('keyword', board.filter.keyword.trim())
  const data = await call('GET', `/api/orders?${params.toString()}`)
  board.rows = data.content
  board.totalElements = data.totalElements
  board.totalPages = data.totalPages
}

async function fetchDash() {
  board.dash = await call('GET', '/api/dashboard/summary')
}

async function fetchInventory() {
  const query = board.inventoryWarehouse ? `?warehouseId=${board.inventoryWarehouse}` : ''
  board.inventory = await call('GET', `/api/inventory${query}`)
}

async function reloadBoard() {
  await Promise.all([fetchOrders(), fetchDash(), fetchInventory()])
}

onMounted(async () => {
  try {
    const [ws, ps] = await Promise.all([call('GET', '/api/warehouses'), call('GET', '/api/products')])
    board.warehouses = ws
    board.products = ps
    await reloadBoard()
  } catch (error) {
    fail(error)
  }
})

async function search() {
  board.page = 0
  banner.value = null
  try {
    await fetchOrders()
  } catch (error) {
    fail(error)
  }
}

async function clearFilters() {
  board.filter.status = ''
  board.filter.warehouseId = ''
  board.filter.keyword = ''
  board.page = 0
  banner.value = null
  try {
    await fetchOrders()
  } catch (error) {
    fail(error)
  }
}

async function turnPage(delta) {
  const next = board.page + delta
  if (next < 0 || next >= board.totalPages) return
  board.page = next
  try {
    await fetchOrders()
  } catch (error) {
    fail(error)
  }
}

async function openOrder(id) {
  try {
    active.value = await call('GET', `/api/orders/${id}`)
    banner.value = null
    approverName.value = ''
    rejectNote.value = ''
  } catch (error) {
    fail(error)
  }
}

function closeOrder() {
  active.value = null
}

function totalOf(order) {
  return order.items.reduce((sum, item) => sum + item.quantity, 0)
}

function startCreate() {
  editor.value = 'create'
  editorError.value = null
  editForm.from = String(board.warehouses[0]?.id ?? '')
  editForm.to = String(board.warehouses[1]?.id ?? '')
  editForm.createdBy = ''
  editForm.version = null
  editForm.lines = [{ productId: String(board.products[0]?.id ?? ''), quantity: 1 }]
}

function startEdit() {
  if (!active.value || active.value.status !== 'DRAFT') return
  editor.value = 'edit'
  editorError.value = null
  editForm.from = String(active.value.fromWarehouse.id)
  editForm.to = String(active.value.toWarehouse.id)
  editForm.createdBy = active.value.createdBy
  editForm.version = active.value.version
  editForm.lines = active.value.items.map((item) => ({
    productId: String(item.productId),
    quantity: item.quantity
  }))
}

function stopEdit() {
  editor.value = null
  editorError.value = null
}

function addLine() {
  editForm.lines.push({ productId: String(board.products[0]?.id ?? ''), quantity: 1 })
}

function dropLine(index) {
  if (editForm.lines.length > 1) editForm.lines.splice(index, 1)
}

function numericOrNull(value) {
  if (value === '' || value === null || value === undefined) return null
  return Number(value)
}

async function saveEditor() {
  busy.value = true
  editorError.value = null
  const payload = {
    fromWarehouseId: numericOrNull(editForm.from),
    toWarehouseId: numericOrNull(editForm.to),
    createdBy: editForm.createdBy,
    items: editForm.lines.map((line) => ({
      productId: numericOrNull(line.productId),
      quantity: numericOrNull(line.quantity)
    }))
  }
  try {
    const saved = editor.value === 'create'
      ? await call('POST', '/api/orders', payload)
      : await call('PUT', `/api/orders/${active.value.id}`, { ...payload, version: editForm.version })
    editor.value = null
    banner.value = null
    active.value = saved
    await reloadBoard()
  } catch (error) {
    editorError.value = { code: error.code || 'ERROR', message: error.message || String(error), details: error.details || [] }
  } finally {
    busy.value = false
  }
}

async function mutate(operation, resetActionInputs) {
  try {
    const updated = await operation()
    banner.value = null
    active.value = updated
    if (resetActionInputs) {
      approverName.value = ''
      rejectNote.value = ''
    }
    await reloadBoard()
  } catch (error) {
    fail(error)
  }
}

function submitOrder() {
  if (!active.value) return
  return mutate(() => call('POST', `/api/orders/${active.value.id}/submit`), false)
}

function approveOrder() {
  if (!active.value) return
  return mutate(
    () => call('POST', `/api/orders/${active.value.id}/approve`, { approvedBy: approverName.value }),
    true
  )
}

function rejectOrder() {
  if (!active.value) return
  return mutate(
    () => call('POST', `/api/orders/${active.value.id}/reject`, {
      approvedBy: approverName.value,
      reason: rejectNote.value
    }),
    true
  )
}

function cancelOrder() {
  if (!active.value) return
  return mutate(() => call('POST', `/api/orders/${active.value.id}/cancel`), false)
}

async function switchInventoryWarehouse() {
  try {
    await fetchInventory()
  } catch (error) {
    fail(error)
  }
}
</script>

<template>
  <main class="board">
    <header class="head">
      <h1>调拨单工作台</h1>
      <button data-testid="create-order" @click="startCreate">新建调拨单</button>
    </header>

    <div v-if="banner" class="alert" data-testid="error-banner">
      <b>{{ banner.code }}</b>: {{ banner.message }}
      <span v-if="banner.details.length"> ({{ banner.details.join('; ') }})</span>
      <button data-testid="error-dismiss" @click="banner = null">×</button>
    </div>

    <section class="cards" data-testid="summary-panel">
      <div class="card"><small>全部订单</small><b data-testid="summary-total-orders">{{ board.dash ? board.dash.totalOrders : '-' }}</b></div>
      <div class="card"><small>草稿</small><b data-testid="summary-draft">{{ statusCount('DRAFT') }}</b></div>
      <div class="card"><small>待审批</small><b data-testid="summary-pending">{{ statusCount('PENDING') }}</b></div>
      <div class="card"><small>已通过</small><b data-testid="summary-approved">{{ statusCount('APPROVED') }}</b></div>
      <div class="card"><small>低库存项</small><b data-testid="summary-low-stock">{{ board.dash ? board.dash.lowStockCount : '-' }}</b></div>
    </section>

    <section class="toolbar">
      <select data-testid="filter-status" v-model="board.filter.status">
        <option value="">全部状态</option>
        <option v-for="s in statuses" :key="s" :value="s">{{ s }}</option>
      </select>
      <select data-testid="filter-warehouse" v-model="board.filter.warehouseId">
        <option value="">全部仓库</option>
        <option v-for="w in board.warehouses" :key="w.id" :value="String(w.id)">{{ w.code }}</option>
      </select>
      <input data-testid="filter-keyword" v-model="board.filter.keyword" placeholder="单号/创建人" @keyup.enter="search" />
      <button data-testid="filter-submit" @click="search">查询</button>
      <button data-testid="filter-reset" @click="clearFilters">重置</button>
    </section>

    <section class="box">
      <div class="box-head">
        <h2>调拨单列表</h2>
        <span data-testid="pagination-info">{{ board.totalElements }} 条 · 第 {{ board.page + 1 }} / {{ Math.max(board.totalPages, 1) }} 页</span>
      </div>
      <div class="rows">
        <div
          v-for="row in board.rows"
          :key="row.id"
          class="row"
          data-testid="order-row"
          :data-order-id="row.id"
          :data-order-no="row.orderNo"
          :class="{ active: active && active.id === row.id }"
          @click="openOrder(row.id)"
        >
          <span>{{ row.orderNo }}</span>
          <span data-testid="order-status" :data-status="row.status" :class="'tag ' + row.status">{{ row.status }}</span>
          <span>{{ row.fromWarehouse?.code }} → {{ row.toWarehouse?.code }}</span>
          <span>{{ row.itemCount }} 项 / {{ row.totalQuantity }} 件</span>
          <span>{{ row.createdBy }}</span>
          <span>{{ stamp(row.updatedAt) }}</span>
        </div>
      </div>
      <div class="pager">
        <button data-testid="pagination-prev" :disabled="board.page <= 0" @click="turnPage(-1)">上一页</button>
        <button data-testid="pagination-next" :disabled="board.page >= board.totalPages - 1" @click="turnPage(1)">下一页</button>
      </div>
    </section>

    <section v-if="editor" class="box" data-testid="order-form">
      <div class="box-head">
        <h2>{{ editor === 'create' ? '新建调拨单' : '编辑草稿' }} <small v-if="editForm.version !== null" data-testid="form-version">v{{ editForm.version }}</small></h2>
        <button data-testid="form-cancel" @click="stopEdit">取消</button>
      </div>
      <div class="form-line">
        <select data-testid="form-from" v-model="editForm.from">
          <option value="">调出仓库</option>
          <option v-for="w in board.warehouses" :key="w.id" :value="String(w.id)">{{ w.code }} {{ w.name }}</option>
        </select>
        <select data-testid="form-to" v-model="editForm.to">
          <option value="">调入仓库</option>
          <option v-for="w in board.warehouses" :key="w.id" :value="String(w.id)">{{ w.code }} {{ w.name }}</option>
        </select>
        <input data-testid="form-created-by" v-model="editForm.createdBy" placeholder="创建人" />
      </div>
      <div class="lines">
        <div class="box-head">
          <span>商品明细</span>
          <button data-testid="add-item" @click="addLine">添加明细</button>
        </div>
        <div v-for="(line, index) in editForm.lines" :key="index" class="form-line" data-testid="form-item">
          <select :data-testid="`item-product-${index}`" v-model="line.productId">
            <option value="">商品</option>
            <option v-for="p in board.products" :key="p.id" :value="String(p.id)">{{ p.sku }} {{ p.name }}</option>
          </select>
          <input type="number" :data-testid="`item-qty-${index}`" v-model.number="line.quantity" />
          <button :data-testid="`remove-item-${index}`" :disabled="editForm.lines.length <= 1" @click="dropLine(index)">删除</button>
        </div>
      </div>
      <div v-if="editorError" class="alert" data-testid="form-error">
        <b>{{ editorError.code }}</b>: {{ editorError.message }}
        <span v-if="editorError.details.length"> ({{ editorError.details.join('; ') }})</span>
      </div>
      <button data-testid="form-submit" :disabled="busy" @click="saveEditor">保存</button>
    </section>

    <section v-if="active" class="box" data-testid="order-detail">
      <div class="box-head">
        <h2>
          <span data-testid="detail-order-no">{{ active.orderNo }}</span>
          <span class="tag" :class="active.status" data-testid="detail-status">{{ active.status }}</span>
          <small>v<span data-testid="detail-version">{{ active.version }}</span></small>
        </h2>
        <button data-testid="detail-close" @click="closeOrder">关闭</button>
      </div>
      <p data-testid="detail-route">{{ active.fromWarehouse?.code }} → {{ active.toWarehouse?.code }}</p>
      <p>
        创建人：<span data-testid="detail-created-by">{{ active.createdBy }}</span> ·
        审批人：<span data-testid="detail-approved-by">{{ active.approvedBy || '-' }}</span> ·
        总数量：<span data-testid="detail-total-quantity">{{ totalOf(active) }}</span>
      </p>
      <p v-if="active.rejectReason">驳回原因：<span data-testid="detail-reject-reason">{{ active.rejectReason }}</span></p>
      <div v-for="item in active.items" :key="item.productId" class="line-item" data-testid="detail-item" :data-product-id="item.productId">
        <span>{{ item.sku }} {{ item.productName }}</span>
        <span>× <span :data-testid="`detail-qty-${item.productId}`">{{ item.quantity }}</span></span>
        <span>¥{{ item.unitPrice }}</span>
      </div>
      <div v-if="active.status === 'DRAFT' || active.status === 'PENDING'" class="actions">
        <button v-if="active.status === 'DRAFT'" data-testid="action-edit" @click="startEdit">编辑</button>
        <button v-if="active.status === 'DRAFT'" data-testid="action-submit" @click="submitOrder">提交审批</button>
        <template v-if="active.status === 'PENDING'">
          <input data-testid="action-approver" v-model="approverName" placeholder="审批人" />
          <button data-testid="action-approve" @click="approveOrder">通过</button>
          <input data-testid="action-reject-reason" v-model="rejectNote" placeholder="驳回原因" />
          <button data-testid="action-reject" @click="rejectOrder">驳回</button>
        </template>
        <button data-testid="action-cancel" @click="cancelOrder">取消订单</button>
      </div>
    </section>

    <section class="box" data-testid="inventory-panel">
      <div class="box-head">
        <h2>实时库存</h2>
        <span>
          低库存项：<b data-testid="inventory-low-stock-count">{{ board.inventory.lowStockCount }}</b>
          <select data-testid="inventory-warehouse" v-model="board.inventoryWarehouse" @change="switchInventoryWarehouse">
            <option value="">全部仓库</option>
            <option v-for="w in board.warehouses" :key="w.id" :value="String(w.id)">{{ w.code }}</option>
          </select>
          <button data-testid="inventory-refresh" @click="switchInventoryWarehouse">刷新</button>
        </span>
      </div>
      <div class="inv-grid">
        <div
          v-for="item in board.inventory.items"
          :key="`${item.warehouseId}-${item.productId}`"
          class="inv-cell"
          data-testid="inventory-row"
          :data-warehouse-id="item.warehouseId"
          :data-product-id="item.productId"
          :data-quantity="item.quantity"
          :data-reserved="item.reserved"
          :data-available="item.available"
        >
          <span>{{ item.warehouseCode }} · {{ item.sku }}</span>
          <span>可用 {{ item.available }} / 预占 {{ item.reserved }}</span>
          <span v-if="item.lowStock" class="tag low" data-testid="low-stock-row">LOW</span>
        </div>
      </div>
    </section>
  </main>
</template>

<style>
body { margin: 0; font-family: system-ui, sans-serif; background: #f6f7fb; color: #111827; }
.board { max-width: 1100px; margin: 0 auto; padding: 20px; }
.head, .box-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
.box { background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; padding: 12px; margin-bottom: 14px; }
.cards { display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; margin-bottom: 14px; }
.card { background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; padding: 10px; display: flex; flex-direction: column; }
.toolbar { display: flex; gap: 8px; margin-bottom: 14px; flex-wrap: wrap; }
.row { display: grid; grid-template-columns: 110px 100px 110px 110px 1fr 160px; gap: 8px; padding: 8px; border-bottom: 1px solid #eee; cursor: pointer; }
.row.active { background: #eef2ff; }
.line-item { display: flex; gap: 12px; padding: 4px 0; }
.form-line { display: flex; gap: 8px; margin: 8px 0; }
.actions { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
.alert { background: #fee2e2; border: 1px solid #fca5a5; padding: 8px; border-radius: 6px; margin: 8px 0; }
.tag { padding: 2px 8px; border-radius: 10px; background: #e5e7eb; font-size: 12px; }
.tag.low { background: #fde68a; }
.inv-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
.inv-cell { display: flex; flex-direction: column; gap: 2px; border: 1px solid #eee; padding: 6px; }
.pager { display: flex; justify-content: flex-end; gap: 8px; margin-top: 8px; }
</style>
