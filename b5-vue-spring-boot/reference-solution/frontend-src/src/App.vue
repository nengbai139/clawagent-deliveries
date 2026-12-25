<script setup>
import { onMounted, reactive, ref } from 'vue'
import { api } from './api/client.js'

const statuses = ['DRAFT', 'PENDING', 'APPROVED', 'REJECTED', 'CANCELLED']

const pageSize = 5
const page = ref(0)
const totalElements = ref(0)
const totalPages = ref(0)
const orders = ref([])
const warehouses = ref([])
const products = ref([])
const dashboard = ref(null)
const inventory = ref({ items: [], total: 0, lowStockCount: 0, lowStockThreshold: 10 })
const inventoryWarehouseId = ref('')
const filters = reactive({ status: '', keyword: '', warehouseId: '' })

const selectedId = ref(null)
const detail = ref(null)
const error = ref(null)

const approver = ref('')
const rejectReason = ref('')

const formMode = ref(null)
const submitting = ref(false)
const formError = ref(null)
const form = reactive({
  fromWarehouseId: '',
  toWarehouseId: '',
  createdBy: '',
  items: [],
  version: null
})

function toError(e) {
  return {
    code: e?.code || 'ERROR',
    message: e?.message || String(e),
    details: e?.details || []
  }
}

function countOf(status) {
  return dashboard.value?.countsByStatus?.[status] ?? 0
}

function formatTime(iso) {
  if (!iso) return ''
  return String(iso).replace('T', ' ').slice(0, 19)
}

async function loadMeta() {
  try {
    const [ws, ps] = await Promise.all([api.fetchWarehouses(), api.fetchProducts()])
    warehouses.value = ws
    products.value = ps
  } catch (e) {
    error.value = toError(e)
  }
}

async function loadDashboard() {
  try {
    dashboard.value = await api.fetchDashboard()
  } catch (e) {
    error.value = toError(e)
  }
}

async function loadOrders() {
  try {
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
  } catch (e) {
    error.value = toError(e)
  }
}

async function loadInventory() {
  try {
    inventory.value = await api.fetchInventory({ warehouseId: inventoryWarehouseId.value })
  } catch (e) {
    error.value = toError(e)
  }
}

async function refreshAll() {
  await Promise.all([loadOrders(), loadDashboard(), loadInventory()])
}

onMounted(async () => {
  await loadMeta()
  await refreshAll()
})

async function applyFilters() {
  page.value = 0
  error.value = null
  await loadOrders()
}

async function resetFilters() {
  filters.status = ''
  filters.keyword = ''
  filters.warehouseId = ''
  page.value = 0
  error.value = null
  await loadOrders()
}

async function goPage(target) {
  if (target < 0 || target >= totalPages.value) return
  page.value = target
  await loadOrders()
}

async function selectOrder(id) {
  try {
    const data = await api.fetchOrder(id)
    detail.value = data
    selectedId.value = id
    error.value = null
    approver.value = ''
    rejectReason.value = ''
  } catch (e) {
    error.value = toError(e)
  }
}

function closeDetail() {
  detail.value = null
  selectedId.value = null
}

function openCreate() {
  formMode.value = 'create'
  form.fromWarehouseId = warehouses.value[0] ? String(warehouses.value[0].id) : ''
  form.toWarehouseId = warehouses.value[1] ? String(warehouses.value[1].id) : ''
  form.createdBy = ''
  form.items = [{ productId: products.value[0] ? String(products.value[0].id) : '', quantity: 1 }]
  form.version = null
  formError.value = null
}

function openEdit() {
  if (!detail.value || detail.value.status !== 'DRAFT') return
  formMode.value = 'edit'
  form.fromWarehouseId = String(detail.value.fromWarehouse.id)
  form.toWarehouseId = String(detail.value.toWarehouse.id)
  form.createdBy = detail.value.createdBy
  form.items = detail.value.items.map((i) => ({
    productId: String(i.productId),
    quantity: i.quantity
  }))
  form.version = detail.value.version
  formError.value = null
}

function closeForm() {
  formMode.value = null
  formError.value = null
}

function addItem() {
  form.items.push({
    productId: products.value[0] ? String(products.value[0].id) : '',
    quantity: 1
  })
}

function removeItem(index) {
  if (form.items.length <= 1) return
  form.items.splice(index, 1)
}

function toIdOrNull(value) {
  return value === '' || value === null || value === undefined ? null : Number(value)
}

function toQtyOrNull(value) {
  return value === '' || value === null || value === undefined ? null : Number(value)
}

async function submitForm() {
  submitting.value = true
  formError.value = null
  const payload = {
    fromWarehouseId: toIdOrNull(form.fromWarehouseId),
    toWarehouseId: toIdOrNull(form.toWarehouseId),
    createdBy: form.createdBy,
    items: form.items.map((item) => ({
      productId: toIdOrNull(item.productId),
      quantity: toQtyOrNull(item.quantity)
    }))
  }
  try {
    const saved = formMode.value === 'create'
      ? await api.createOrder(payload)
      : await api.updateOrder(detail.value.id, { ...payload, version: form.version })
    formMode.value = null
    error.value = null
    detail.value = saved
    selectedId.value = saved.id
    await refreshAll()
  } catch (e) {
    formError.value = toError(e)
  } finally {
    submitting.value = false
  }
}

async function runAction(fn, onSuccess) {
  try {
    const updated = await fn()
    error.value = null
    detail.value = updated
    selectedId.value = updated.id
    if (onSuccess) onSuccess()
    await refreshAll()
  } catch (e) {
    error.value = toError(e)
  }
}

function doSubmit() {
  if (!detail.value) return
  return runAction(() => api.submitOrder(detail.value.id))
}

function doApprove() {
  if (!detail.value) return
  return runAction(
    () => api.approveOrder(detail.value.id, approver.value),
    () => { approver.value = ''; rejectReason.value = '' }
  )
}

function doReject() {
  if (!detail.value) return
  return runAction(
    () => api.rejectOrder(detail.value.id, approver.value, rejectReason.value),
    () => { approver.value = ''; rejectReason.value = '' }
  )
}

function doCancel() {
  if (!detail.value) return
  return runAction(() => api.cancelOrder(detail.value.id))
}
</script>

<template>
  <div class="app">
    <header class="topbar">
      <div>
        <h1>调拨单工作台</h1>
        <p class="sub">仓间库存调拨 · 创建 / 提交 / 审批 / 取消</p>
      </div>
      <button data-testid="create-order" class="btn primary" @click="openCreate">新建调拨单</button>
    </header>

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

    <div v-if="error" class="banner error" data-testid="error-banner">
      <strong>{{ error.code }}</strong>: {{ error.message }}
      <ul v-if="error.details.length">
        <li v-for="(d, i) in error.details" :key="i">{{ d }}</li>
      </ul>
      <button class="link" data-testid="error-dismiss" @click="error = null">关闭</button>
    </div>

    <section class="filters">
      <select data-testid="filter-status" v-model="filters.status">
        <option value="">全部状态</option>
        <option v-for="s in statuses" :key="s" :value="s">{{ s }}</option>
      </select>
      <select data-testid="filter-warehouse" v-model="filters.warehouseId">
        <option value="">全部仓库</option>
        <option v-for="w in warehouses" :key="w.id" :value="String(w.id)">{{ w.code }} {{ w.name }}</option>
      </select>
      <input
        data-testid="filter-keyword"
        v-model="filters.keyword"
        placeholder="单号 / 创建人"
        @keyup.enter="applyFilters"
      />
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
            :class="{ selected: o.id === selectedId }"
            @click="selectOrder(o.id)"
          >
            <td class="mono">{{ o.orderNo }}</td>
            <td>
              <span
                class="badge"
                :class="o.status.toLowerCase()"
                data-testid="order-status"
                :data-status="o.status"
              >{{ o.status }}</span>
            </td>
            <td>{{ o.fromWarehouse?.code }} → {{ o.toWarehouse?.code }}</td>
            <td>{{ o.itemCount }}</td>
            <td>{{ o.totalQuantity }}</td>
            <td>{{ o.createdBy }}</td>
            <td>{{ formatTime(o.updatedAt) }}</td>
          </tr>
          <tr v-if="!orders.length">
            <td colspan="7" class="empty">暂无数据</td>
          </tr>
        </tbody>
      </table>
      <div class="pager">
        <button
          data-testid="pagination-prev"
          class="btn ghost"
          :disabled="page <= 0"
          @click="goPage(page - 1)"
        >上一页</button>
        <button
          data-testid="pagination-next"
          class="btn ghost"
          :disabled="page >= totalPages - 1"
          @click="goPage(page + 1)"
        >下一页</button>
      </div>
    </section>

    <section v-if="formMode" class="panel form-panel" data-testid="order-form">
      <div class="panel-head">
        <h2>
          {{ formMode === 'create' ? '新建调拨单' : '编辑草稿' }}
          <span v-if="form.version !== null" class="muted" data-testid="form-version">v{{ form.version }}</span>
        </h2>
        <button data-testid="form-cancel" class="btn ghost" @click="closeForm">取消</button>
      </div>
      <div class="form-grid">
        <label>
          调出仓库
          <select data-testid="form-from" v-model="form.fromWarehouseId">
            <option value="">请选择</option>
            <option v-for="w in warehouses" :key="w.id" :value="String(w.id)">{{ w.code }} {{ w.name }}</option>
          </select>
        </label>
        <label>
          调入仓库
          <select data-testid="form-to" v-model="form.toWarehouseId">
            <option value="">请选择</option>
            <option v-for="w in warehouses" :key="w.id" :value="String(w.id)">{{ w.code }} {{ w.name }}</option>
          </select>
        </label>
        <label>
          创建人
          <input data-testid="form-created-by" v-model="form.createdBy" placeholder="例如 alice" />
        </label>
      </div>
      <div class="items-editor">
        <div class="items-head">
          <span>商品明细</span>
          <button data-testid="add-item" class="btn ghost" @click="addItem">+ 添加明细</button>
        </div>
        <div v-for="(item, idx) in form.items" :key="idx" class="item-row" data-testid="form-item">
          <select :data-testid="`item-product-${idx}`" v-model="item.productId">
            <option value="">请选择商品</option>
            <option v-for="p in products" :key="p.id" :value="String(p.id)">{{ p.sku }} {{ p.name }}</option>
          </select>
          <input
            type="number"
            min="1"
            :data-testid="`item-qty-${idx}`"
            v-model.number="item.quantity"
          />
          <button
            class="btn ghost"
            :data-testid="`remove-item-${idx}`"
            :disabled="form.items.length <= 1"
            @click="removeItem(idx)"
          >删除</button>
        </div>
      </div>
      <div v-if="formError" class="banner error" data-testid="form-error">
        <strong>{{ formError.code }}</strong>: {{ formError.message }}
        <ul v-if="formError.details.length">
          <li v-for="(d, i) in formError.details" :key="i">{{ d }}</li>
        </ul>
      </div>
      <div class="form-actions">
        <button data-testid="form-submit" class="btn primary" :disabled="submitting" @click="submitForm">
          {{ formMode === 'create' ? '创建' : '保存修改' }}
        </button>
      </div>
    </section>

    <section v-if="detail" class="panel detail-panel" data-testid="order-detail">
      <div class="panel-head">
        <h2>
          <span data-testid="detail-order-no">{{ detail.orderNo }}</span>
          <span class="badge" :class="detail.status.toLowerCase()" data-testid="detail-status">{{ detail.status }}</span>
          <span class="muted">v<span data-testid="detail-version">{{ detail.version }}</span></span>
        </h2>
        <button data-testid="detail-close" class="btn ghost" @click="closeDetail">关闭</button>
      </div>
      <div class="detail-grid">
        <div>
          <span class="muted">调拨路径</span>
          <div data-testid="detail-route">{{ detail.fromWarehouse?.code }} → {{ detail.toWarehouse?.code }}</div>
        </div>
        <div>
          <span class="muted">创建人</span>
          <div data-testid="detail-created-by">{{ detail.createdBy }}</div>
        </div>
        <div>
          <span class="muted">审批人</span>
          <div data-testid="detail-approved-by">{{ detail.approvedBy || '-' }}</div>
        </div>
        <div>
          <span class="muted">总数量</span>
          <div data-testid="detail-total-quantity">{{ detail.totalQuantity }}</div>
        </div>
      </div>
      <div v-if="detail.rejectReason" class="muted" style="margin-bottom: 10px">
        驳回原因：<span data-testid="detail-reject-reason">{{ detail.rejectReason }}</span>
      </div>
      <table class="table compact">
        <thead>
          <tr>
            <th>SKU</th>
            <th>商品</th>
            <th>数量</th>
            <th>单价</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="it in detail.items"
            :key="it.productId"
            data-testid="detail-item"
            :data-product-id="it.productId"
          >
            <td class="mono">{{ it.sku }}</td>
            <td>{{ it.productName }}</td>
            <td :data-testid="`detail-qty-${it.productId}`">{{ it.quantity }}</td>
            <td>{{ it.unitPrice }}</td>
          </tr>
        </tbody>
      </table>
      <div v-if="detail.status === 'DRAFT' || detail.status === 'PENDING'" class="actions">
        <button
          v-if="detail.status === 'DRAFT'"
          data-testid="action-edit"
          class="btn"
          @click="openEdit"
        >编辑</button>
        <button
          v-if="detail.status === 'DRAFT'"
          data-testid="action-submit"
          class="btn primary"
          @click="doSubmit"
        >提交审批</button>
        <template v-if="detail.status === 'PENDING'">
          <div class="action-group">
            <label>
              审批人
              <input data-testid="action-approver" v-model="approver" placeholder="不能与创建人相同" />
            </label>
            <button data-testid="action-approve" class="btn primary" @click="doApprove">通过</button>
          </div>
          <div class="action-group">
            <label>
              驳回原因
              <input data-testid="action-reject-reason" v-model="rejectReason" placeholder="必填" />
            </label>
            <button data-testid="action-reject" class="btn danger" @click="doReject">驳回</button>
          </div>
        </template>
        <button data-testid="action-cancel" class="btn ghost" @click="doCancel">取消订单</button>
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
            <th>仓库</th>
            <th>SKU</th>
            <th>商品</th>
            <th>在库</th>
            <th>预占</th>
            <th>可用</th>
            <th>状态</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in inventory.items"
            :key="`${row.warehouseId}-${row.productId}`"
            data-testid="inventory-row"
            :data-warehouse-id="row.warehouseId"
            :data-product-id="row.productId"
            :data-quantity="row.quantity"
            :data-reserved="row.reserved"
            :data-available="row.available"
            :class="{ low: row.lowStock }"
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
