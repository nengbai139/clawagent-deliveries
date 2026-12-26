import { describe, it, expect, afterEach } from 'vitest'
import App from '@app/App.vue'
import {
  allByTestId,
  byTestId,
  findInventoryRow,
  findOrderRow,
  mountApp,
  waitFor,
  waitInventory
} from './support/helpers.js'

let wrapper = null

afterEach(() => {
  if (wrapper) {
    wrapper.unmount()
    wrapper = null
  }
})

async function open() {
  wrapper = await mountApp(App)
  return wrapper
}

describe('调拨单工作台 · 前端功能与接口联动（真实 Spring Boot 后端）', () => {
  it('渲染种子汇总、列表、低库存标记', async () => {
    await open()
    expect(allByTestId(wrapper, 'order-row').length).toBe(5)
    expect(byTestId(wrapper, 'summary-total-orders').text()).toBe('5')
    expect(byTestId(wrapper, 'summary-draft').text()).toBe('1')
    expect(byTestId(wrapper, 'summary-pending').text()).toBe('1')
    expect(byTestId(wrapper, 'summary-approved').text()).toBe('1')
    expect(byTestId(wrapper, 'summary-low-stock').text()).toBe('1')
    expect(byTestId(wrapper, 'pagination-info').text()).toContain('5 条')

    const rows = allByTestId(wrapper, 'order-row')
    expect(rows[0].attributes('data-order-no')).toBe('TR-000005')
    expect(rows[0].text()).toContain('CANCELLED')
    expect(rows[4].attributes('data-order-no')).toBe('TR-000001')
    expect(rows[4].text()).toContain('DRAFT')
    expect(allByTestId(wrapper, 'inventory-row').length).toBe(15)
    expect(allByTestId(wrapper, 'low-stock-row').length).toBe(1)
    expect(byTestId(wrapper, 'inventory-low-stock-count').text()).toBe('1')
  })

  it('按状态筛选并重置', async () => {
    await open()
    await byTestId(wrapper, 'filter-status').setValue('PENDING')
    await byTestId(wrapper, 'filter-submit').trigger('click')
    await waitFor(() => allByTestId(wrapper, 'order-row').length === 1, {
      message: 'one pending row'
    })
    const row = allByTestId(wrapper, 'order-row')[0]
    expect(row.attributes('data-order-no')).toBe('TR-000002')
    expect(row.find('[data-testid="order-status"]').text()).toBe('PENDING')
    expect(byTestId(wrapper, 'pagination-info').text()).toContain('1 条')

    await byTestId(wrapper, 'filter-reset').trigger('click')
    await waitFor(() => allByTestId(wrapper, 'order-row').length === 5, {
      message: 'reset to five rows'
    })
  })

  it('按关键字与仓库筛选并重置', async () => {
    await open()
    await byTestId(wrapper, 'filter-keyword').setValue('alice')
    await byTestId(wrapper, 'filter-submit').trigger('click')
    await waitFor(() => allByTestId(wrapper, 'order-row').length === 2, {
      message: 'alice two rows'
    })
    expect(allByTestId(wrapper, 'order-row')[0].attributes('data-order-no')).toBe('TR-000005')
    expect(allByTestId(wrapper, 'order-row')[1].attributes('data-order-no')).toBe('TR-000001')

    await byTestId(wrapper, 'filter-reset').trigger('click')
    await waitFor(() => allByTestId(wrapper, 'order-row').length === 5, {
      message: 'reset after keyword'
    })

    await byTestId(wrapper, 'filter-warehouse').setValue('2')
    await byTestId(wrapper, 'filter-submit').trigger('click')
    await waitFor(() => allByTestId(wrapper, 'order-row').length === 3, {
      message: 'warehouse 2 rows'
    })
    const nos = allByTestId(wrapper, 'order-row').map((r) => r.attributes('data-order-no'))
    expect(nos).toEqual(['TR-000005', 'TR-000002', 'TR-000001'])

    await byTestId(wrapper, 'filter-reset').trigger('click')
    await waitFor(() => allByTestId(wrapper, 'order-row').length === 5, {
      message: 'reset after warehouse'
    })
  })

  it('新建调拨单：动态明细提交后刷新列表、汇总与详情', async () => {
    await open()
    await byTestId(wrapper, 'create-order').trigger('click')
    expect(byTestId(wrapper, 'order-form').exists()).toBe(true)

    await byTestId(wrapper, 'form-from').setValue('1')
    await byTestId(wrapper, 'form-to').setValue('2')
    await byTestId(wrapper, 'form-created-by').setValue('tester')
    await byTestId(wrapper, 'item-product-0').setValue('1')
    await byTestId(wrapper, 'item-qty-0').setValue('5')

    await byTestId(wrapper, 'add-item').trigger('click')
    await waitFor(() => allByTestId(wrapper, 'form-item').length === 2, {
      message: 'second item row'
    })
    await byTestId(wrapper, 'item-product-1').setValue('2')
    await byTestId(wrapper, 'item-qty-1').setValue('3')
    await byTestId(wrapper, 'form-submit').trigger('click')

    await waitFor(() => !byTestId(wrapper, 'order-form').exists(), {
      message: 'form closed after create'
    })
    await waitFor(
      () =>
        byTestId(wrapper, 'summary-total-orders').text() === '6' &&
        byTestId(wrapper, 'pagination-info').text().includes('6 条') &&
        allByTestId(wrapper, 'order-row').length === 5 &&
        allByTestId(wrapper, 'order-row')[0].attributes('data-order-no') === 'TR-000006',
      { message: 'list and summary refreshed to 6 orders' }
    )
    expect(byTestId(wrapper, 'summary-draft').text()).toBe('2')
    const first = allByTestId(wrapper, 'order-row')[0]
    expect(first.find('[data-testid="order-status"]').text()).toBe('DRAFT')

    await waitFor(() => byTestId(wrapper, 'detail-order-no').text() === 'TR-000006', {
      message: 'created detail visible'
    })
    expect(byTestId(wrapper, 'detail-status').text()).toBe('DRAFT')
    expect(byTestId(wrapper, 'detail-total-quantity').text()).toBe('8')
    expect(byTestId(wrapper, 'detail-version').text()).toBe('0')
    expect(allByTestId(wrapper, 'detail-item').length).toBe(2)
  })

  it('分页：6 条数据时第二页展示最早一条', async () => {
    await open()
    expect(byTestId(wrapper, 'pagination-info').text()).toContain('6 条')
    await byTestId(wrapper, 'pagination-next').trigger('click')
    await waitFor(() => allByTestId(wrapper, 'order-row').length === 1, {
      message: 'second page single row'
    })
    expect(allByTestId(wrapper, 'order-row')[0].attributes('data-order-no')).toBe('TR-000001')
    expect(byTestId(wrapper, 'pagination-info').text()).toContain('2 / 2')
    await byTestId(wrapper, 'pagination-prev').trigger('click')
    await waitFor(() => allByTestId(wrapper, 'order-row').length === 5, {
      message: 'back to first page'
    })
  })

  it('编辑草稿：修改明细数量并递增版本号', async () => {
    await open()
    await findOrderRow(wrapper, 'TR-000006').trigger('click')
    await waitFor(() => byTestId(wrapper, 'detail-order-no').text() === 'TR-000006', {
      message: 'detail loaded'
    })
    expect(byTestId(wrapper, 'detail-total-quantity').text()).toBe('8')
    await byTestId(wrapper, 'action-edit').trigger('click')
    await waitFor(() => byTestId(wrapper, 'order-form').exists(), { message: 'edit form' })
    expect(byTestId(wrapper, 'form-version').text()).toBe('v0')
    await byTestId(wrapper, 'item-qty-0').setValue('7')
    await byTestId(wrapper, 'form-submit').trigger('click')

    await waitFor(() => !byTestId(wrapper, 'order-form').exists(), {
      message: 'edit form closed'
    })
    await waitFor(() => byTestId(wrapper, 'detail-version').text() === '1', {
      message: 'version bumped to 1'
    })
    expect(byTestId(wrapper, 'detail-total-quantity').text()).toBe('10')
    expect(byTestId(wrapper, 'detail-qty-1').text()).toBe('7')
    expect(byTestId(wrapper, 'detail-qty-2').text()).toBe('3')
  })

  it('提交审批：状态变 PENDING 并按明细预占库存', async () => {
    await open()
    await findOrderRow(wrapper, 'TR-000006').trigger('click')
    await waitFor(() => byTestId(wrapper, 'detail-status').text() === 'DRAFT', {
      message: 'draft detail'
    })
    await byTestId(wrapper, 'action-submit').trigger('click')
    await waitFor(() => byTestId(wrapper, 'detail-status').text() === 'PENDING', {
      message: 'status pending'
    })
    expect(byTestId(wrapper, 'detail-version').text()).toBe('2')
    expect(byTestId(wrapper, 'action-submit').exists()).toBe(false)
    expect(byTestId(wrapper, 'action-approve').exists()).toBe(true)
    await waitFor(() => byTestId(wrapper, 'summary-pending').text() === '2', {
      message: 'summary pending 2'
    })
    await waitInventory(wrapper, 1, 1, { quantity: 120, reserved: 7, available: 113 })
    await waitInventory(wrapper, 1, 2, { quantity: 300, reserved: 3, available: 297 })
  })

  it('审批：同人审批被拒，换审批人通过并完成库存调拨', async () => {
    await open()
    await findOrderRow(wrapper, 'TR-000006').trigger('click')
    await waitFor(() => byTestId(wrapper, 'detail-status').text() === 'PENDING', {
      message: 'pending detail'
    })

    await byTestId(wrapper, 'action-approver').setValue('tester')
    await byTestId(wrapper, 'action-approve').trigger('click')
    await waitFor(() => byTestId(wrapper, 'error-banner').exists(), {
      message: 'same approver error banner'
    })
    expect(byTestId(wrapper, 'error-banner').text()).toContain('SAME_APPROVER_NOT_ALLOWED')
    expect(byTestId(wrapper, 'detail-status').text()).toBe('PENDING')

    await byTestId(wrapper, 'action-approver').setValue('alice')
    await byTestId(wrapper, 'action-approve').trigger('click')
    await waitFor(() => byTestId(wrapper, 'detail-status').text() === 'APPROVED', {
      message: 'status approved'
    })
    expect(byTestId(wrapper, 'error-banner').exists()).toBe(false)
    expect(byTestId(wrapper, 'detail-approved-by').text()).toBe('alice')
    expect(byTestId(wrapper, 'detail-version').text()).toBe('3')
    expect(byTestId(wrapper, 'action-approve').exists()).toBe(false)
    await waitFor(() => byTestId(wrapper, 'summary-approved').text() === '2', {
      message: 'summary approved 2'
    })
    await waitFor(() => byTestId(wrapper, 'summary-pending').text() === '1', {
      message: 'summary pending back to 1'
    })
    await waitInventory(wrapper, 1, 1, { quantity: 113, reserved: 0, available: 113 })
    await waitInventory(wrapper, 2, 1, { quantity: 57, reserved: 0, available: 57 })
    await waitInventory(wrapper, 1, 2, { quantity: 297, reserved: 0, available: 297 })
    await waitInventory(wrapper, 2, 2, { quantity: 23, reserved: 10, available: 13 })
  })

  it('驳回：同人/空原因被拒，合法驳回释放预占库存', async () => {
    await open()
    await findOrderRow(wrapper, 'TR-000002').trigger('click')
    await waitFor(() => byTestId(wrapper, 'detail-order-no').text() === 'TR-000002', {
      message: 'seed pending detail'
    })
    await waitInventory(wrapper, 2, 2, { quantity: 23, reserved: 10, available: 13 })

    await byTestId(wrapper, 'action-approver').setValue('bob')
    await byTestId(wrapper, 'action-reject-reason').setValue('不符合')
    await byTestId(wrapper, 'action-reject').trigger('click')
    await waitFor(
      () => byTestId(wrapper, 'error-banner').exists() &&
        byTestId(wrapper, 'error-banner').text().includes('SAME_APPROVER_NOT_ALLOWED'),
      { message: 'same approver reject error' }
    )
    expect(byTestId(wrapper, 'detail-status').text()).toBe('PENDING')

    await byTestId(wrapper, 'action-approver').setValue('carol')
    await byTestId(wrapper, 'action-reject-reason').setValue('')
    await byTestId(wrapper, 'action-reject').trigger('click')
    await waitFor(
      () => byTestId(wrapper, 'error-banner').exists() &&
        byTestId(wrapper, 'error-banner').text().includes('VALIDATION_ERROR'),
      { message: 'blank reason validation error' }
    )
    expect(byTestId(wrapper, 'detail-status').text()).toBe('PENDING')

    await byTestId(wrapper, 'action-reject-reason').setValue('不符合调拨计划')
    await byTestId(wrapper, 'action-reject').trigger('click')
    await waitFor(() => byTestId(wrapper, 'detail-status').text() === 'REJECTED', {
      message: 'rejected'
    })
    expect(byTestId(wrapper, 'error-banner').exists()).toBe(false)
    expect(byTestId(wrapper, 'detail-reject-reason').text()).toBe('不符合调拨计划')
    expect(byTestId(wrapper, 'detail-approved-by').text()).toBe('carol')
    await waitFor(() => byTestId(wrapper, 'summary-pending').text() === '0', {
      message: 'summary pending 0'
    })
    await waitInventory(wrapper, 2, 2, { quantity: 23, reserved: 0, available: 23 })
  })

  it('库存不足：提交报错并保持草稿，取消草稿成功', async () => {
    await open()
    await byTestId(wrapper, 'create-order').trigger('click')
    await byTestId(wrapper, 'form-from').setValue('3')
    await byTestId(wrapper, 'form-to').setValue('1')
    await byTestId(wrapper, 'form-created-by').setValue('tester')
    await byTestId(wrapper, 'item-product-0').setValue('1')
    await byTestId(wrapper, 'item-qty-0').setValue('999')
    await byTestId(wrapper, 'form-submit').trigger('click')

    await waitFor(() => byTestId(wrapper, 'detail-order-no').text() === 'TR-000007', {
      message: 'draft TR-000007 detail'
    })
    expect(byTestId(wrapper, 'detail-status').text()).toBe('DRAFT')

    await byTestId(wrapper, 'action-submit').trigger('click')
    await waitFor(
      () => byTestId(wrapper, 'error-banner').exists() &&
        byTestId(wrapper, 'error-banner').text().includes('INSUFFICIENT_STOCK'),
      { message: 'insufficient stock banner' }
    )
    expect(byTestId(wrapper, 'detail-status').text()).toBe('DRAFT')
    await waitInventory(wrapper, 3, 1, { quantity: 10, reserved: 0, available: 10 })

    await byTestId(wrapper, 'action-cancel').trigger('click')
    await waitFor(() => byTestId(wrapper, 'detail-status').text() === 'CANCELLED', {
      message: 'draft cancelled'
    })
    expect(byTestId(wrapper, 'error-banner').exists()).toBe(false)
  })

  it('取消待审批单：释放预占库存', async () => {
    await open()
    await byTestId(wrapper, 'create-order').trigger('click')
    await byTestId(wrapper, 'form-from').setValue('1')
    await byTestId(wrapper, 'form-to').setValue('2')
    await byTestId(wrapper, 'form-created-by').setValue('tester')
    await byTestId(wrapper, 'item-product-0').setValue('4')
    await byTestId(wrapper, 'item-qty-0').setValue('5')
    await byTestId(wrapper, 'form-submit').trigger('click')

    await waitFor(() => byTestId(wrapper, 'detail-order-no').text() === 'TR-000008', {
      message: 'draft TR-000008 detail'
    })
    await byTestId(wrapper, 'action-submit').trigger('click')
    await waitFor(() => byTestId(wrapper, 'detail-status').text() === 'PENDING', {
      message: 'TR-000008 pending'
    })
    await waitInventory(wrapper, 1, 4, { quantity: 80, reserved: 5, available: 75 })

    await byTestId(wrapper, 'action-cancel').trigger('click')
    await waitFor(() => byTestId(wrapper, 'detail-status').text() === 'CANCELLED', {
      message: 'TR-000008 cancelled'
    })
    await waitInventory(wrapper, 1, 4, { quantity: 80, reserved: 0, available: 80 })
    expect(byTestId(wrapper, 'action-submit').exists()).toBe(false)
    expect(byTestId(wrapper, 'action-cancel').exists()).toBe(false)
  })

  it('表单校验错误：同仓创建被拒且表单保持打开', async () => {
    await open()
    await byTestId(wrapper, 'create-order').trigger('click')
    await byTestId(wrapper, 'form-from').setValue('1')
    await byTestId(wrapper, 'form-to').setValue('1')
    await byTestId(wrapper, 'form-created-by').setValue('tester')
    await byTestId(wrapper, 'item-product-0').setValue('1')
    await byTestId(wrapper, 'item-qty-0').setValue('1')
    await byTestId(wrapper, 'form-submit').trigger('click')

    await waitFor(() => byTestId(wrapper, 'form-error').exists(), {
      message: 'form error shown'
    })
    expect(byTestId(wrapper, 'form-error').text()).toContain('SAME_WAREHOUSE')
    expect(byTestId(wrapper, 'order-form').exists()).toBe(true)
    expect(byTestId(wrapper, 'summary-total-orders').text()).toBe('8')

    await byTestId(wrapper, 'form-cancel').trigger('click')
    expect(byTestId(wrapper, 'order-form').exists()).toBe(false)
  })

  it('库存面板：仓库筛选与低库存高亮', async () => {
    await open()
    await byTestId(wrapper, 'inventory-warehouse').setValue('2')
    await waitFor(() => allByTestId(wrapper, 'inventory-row').length === 5, {
      message: 'inventory filtered to warehouse 2'
    })
    expect(
      allByTestId(wrapper, 'inventory-row').every(
        (r) => r.attributes('data-warehouse-id') === '2'
      )
    ).toBe(true)
    expect(allByTestId(wrapper, 'low-stock-row').length).toBe(1)
    expect(findInventoryRow(wrapper, 2, 4).attributes('data-available')).toBe('0')

    await byTestId(wrapper, 'inventory-warehouse').setValue('')
    await waitFor(() => allByTestId(wrapper, 'inventory-row').length === 15, {
      message: 'inventory all warehouses'
    })
    expect(allByTestId(wrapper, 'low-stock-row').length).toBe(1)
    expect(byTestId(wrapper, 'summary-low-stock').text()).toBe('1')
  })
})
