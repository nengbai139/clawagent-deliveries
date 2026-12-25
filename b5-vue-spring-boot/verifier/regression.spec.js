import { describe, it, expect, afterEach } from 'vitest'
import App from '@app/App.vue'
import {
  allByTestId,
  apiJson,
  apiRaw,
  byTestId,
  findOrderRow,
  median,
  mountApp,
  p95,
  waitFor
} from './support/helpers.js'

let wrapper = null

afterEach(() => {
  if (wrapper) {
    wrapper.unmount()
    wrapper = null
  }
})

async function totalStockQuantity() {
  const dashboard = await apiJson('GET', '/api/dashboard/summary')
  return dashboard.totalStockQuantity
}

async function inventoryRow(warehouseId, productId) {
  const inv = await apiJson('GET', `/api/inventory?warehouseId=${warehouseId}`)
  return inv.items.find((i) => Number(i.productId) === Number(productId))
}

describe('调拨单工作台 · 回归、正确性与性能（真实 Spring Boot 后端）', () => {
  it('种子数据完整性与库存守恒', async () => {
    const orders = await apiJson('GET', '/api/orders?page=0&size=10')
    expect(orders.totalElements).toBe(5)
    expect(orders.content.map((o) => o.status).sort()).toEqual([
      'APPROVED',
      'CANCELLED',
      'DRAFT',
      'PENDING',
      'REJECTED'
    ])
    expect(orders.content[0].orderNo).toBe('TR-000005')

    const inv = await apiJson('GET', '/api/inventory')
    expect(inv.items.length).toBe(15)
    const totalQty = inv.items.reduce((sum, i) => sum + i.quantity, 0)
    const totalReserved = inv.items.reduce((sum, i) => sum + i.reserved, 0)
    expect(totalQty).toBe(955)
    expect(totalReserved).toBe(10)
    expect(inv.lowStockCount).toBe(1)

    const dashboard = await apiJson('GET', '/api/dashboard/summary')
    expect(dashboard.totalOrders).toBe(5)
    expect(dashboard.totalStockQuantity).toBe(955)
    expect(dashboard.lowStockThreshold).toBe(10)
    expect(dashboard.countsByStatus).toEqual({
      DRAFT: 1,
      PENDING: 1,
      APPROVED: 1,
      REJECTED: 1,
      CANCELLED: 1
    })

    const detail = await apiJson('GET', '/api/orders/1')
    expect(detail.items.map((i) => i.productId)).toEqual([1, 2])
    expect(detail.items.map((i) => i.quantity)).toEqual([10, 20])
    expect(detail.totalQuantity).toBe(30)
    expect(detail.version).toBe(0)
  })

  it('既有查询能力回归：分页、筛选、错误响应', async () => {
    const p0 = await apiJson('GET', '/api/orders?page=0&size=2')
    expect(p0.totalElements).toBe(5)
    expect(p0.totalPages).toBe(3)
    expect(p0.content.map((o) => o.id)).toEqual([5, 4])
    const p1 = await apiJson('GET', '/api/orders?page=1&size=2')
    expect(p1.content.map((o) => o.id)).toEqual([3, 2])
    const p2 = await apiJson('GET', '/api/orders?page=2&size=2')
    expect(p2.content.map((o) => o.id)).toEqual([1])

    const draft = await apiJson('GET', '/api/orders?status=DRAFT')
    expect(draft.content.map((o) => o.id)).toEqual([1])
    const bob = await apiJson('GET', '/api/orders?keyword=bob')
    expect(bob.content.map((o) => o.id)).toEqual([4, 2])
    const gz = await apiJson('GET', '/api/orders?warehouseId=3')
    expect(gz.content.map((o) => o.id)).toEqual([4, 3, 2])
    const combined = await apiJson('GET', '/api/orders?status=PENDING&warehouseId=2')
    expect(combined.content.map((o) => o.id)).toEqual([2])

    const badStatus = await apiRaw('GET', '/api/orders?status=NOPE')
    expect(badStatus.status).toBe(400)
    expect(badStatus.body.code).toBe('INVALID_STATUS')
    const badPage = await apiRaw('GET', '/api/orders?page=-1')
    expect(badPage.status).toBe(400)
    expect(badPage.body.code).toBe('VALIDATION_ERROR')
    const badSize = await apiRaw('GET', '/api/orders?size=101')
    expect(badSize.status).toBe(400)
    expect(badSize.body.code).toBe('VALIDATION_ERROR')

    const notFound = await apiRaw('GET', '/api/orders/999')
    expect(notFound.status).toBe(404)
    expect(notFound.body.code).toBe('ORDER_NOT_FOUND')
    const badRoute = await apiRaw('GET', '/api/does-not-exist')
    expect(badRoute.status).toBe(404)
    expect(badRoute.body.code).toBe('NOT_FOUND')

    const badInvWh = await apiRaw('GET', '/api/inventory?warehouseId=999')
    expect(badInvWh.status).toBe(404)
    expect(badInvWh.body.code).toBe('WAREHOUSE_NOT_FOUND')
  })

  it('状态机回归：终态与非法跃迁均返回 409 INVALID_STATUS_TRANSITION', async () => {
    const body = {
      fromWarehouseId: 1,
      toWarehouseId: 2,
      createdBy: 'alice',
      items: [{ productId: 1, quantity: 1 }],
      version: 0
    }

    // id 3 → APPROVED
    for (const [method, path, payload] of [
      ['POST', '/api/orders/3/submit', undefined],
      ['POST', '/api/orders/3/approve', { approvedBy: 'bob' }],
      ['POST', '/api/orders/3/reject', { approvedBy: 'bob', reason: 'x' }],
      ['POST', '/api/orders/3/cancel', undefined],
      ['PUT', '/api/orders/3', body]
    ]) {
      const res = await apiRaw(method, path, payload)
      expect(res.status, `${method} ${path}`).toBe(409)
      expect(res.body.code).toBe('INVALID_STATUS_TRANSITION')
    }

    // id 4 → REJECTED
    expect((await apiRaw('POST', '/api/orders/4/approve', { approvedBy: 'carol' })).status).toBe(409)
    expect((await apiRaw('POST', '/api/orders/4/cancel')).status).toBe(409)

    // id 5 → CANCELLED
    expect((await apiRaw('POST', '/api/orders/5/submit')).status).toBe(409)
    expect((await apiRaw('POST', '/api/orders/5/cancel')).status).toBe(409)

    // id 2 → PENDING
    expect((await apiRaw('POST', '/api/orders/2/submit')).status).toBe(409)
    expect((await apiRaw('PUT', '/api/orders/2', body)).status).toBe(409)

    // id 1 → DRAFT
    expect((await apiRaw('POST', '/api/orders/1/approve', { approvedBy: 'bob' })).status).toBe(409)
    expect((await apiRaw('POST', '/api/orders/1/reject', { approvedBy: 'bob', reason: 'x' })).status).toBe(409)

    const seedStillDraft = await apiJson('GET', '/api/orders/1')
    expect(seedStillDraft.status).toBe('DRAFT')
    expect(seedStillDraft.version).toBe(0)
  })

  it('输入校验与乐观锁回归', async () => {
    const cases = [
      [{ fromWarehouseId: 1, toWarehouseId: 1, createdBy: 't', items: [{ productId: 1, quantity: 1 }] }, 400, 'SAME_WAREHOUSE'],
      [{ fromWarehouseId: 1, toWarehouseId: 2, createdBy: 't', items: [] }, 400, 'VALIDATION_ERROR'],
      [{ fromWarehouseId: 1, toWarehouseId: 2, createdBy: 't', items: [{ productId: 1, quantity: 1 }, { productId: 1, quantity: 2 }] }, 400, 'VALIDATION_ERROR'],
      [{ fromWarehouseId: 1, toWarehouseId: 2, createdBy: 't', items: [{ productId: 1, quantity: 0 }] }, 400, 'VALIDATION_ERROR'],
      [{ fromWarehouseId: 1, toWarehouseId: 2, createdBy: 't', items: [{ productId: 1, quantity: 100001 }] }, 400, 'VALIDATION_ERROR'],
      [{ fromWarehouseId: 1, toWarehouseId: 2, createdBy: '   ', items: [{ productId: 1, quantity: 1 }] }, 400, 'VALIDATION_ERROR'],
      [{ fromWarehouseId: 999, toWarehouseId: 2, createdBy: 't', items: [{ productId: 1, quantity: 1 }] }, 404, 'WAREHOUSE_NOT_FOUND'],
      [{ fromWarehouseId: 1, toWarehouseId: 2, createdBy: 't', items: [{ productId: 999, quantity: 1 }] }, 404, 'PRODUCT_NOT_FOUND']
    ]
    for (const [payload, status, code] of cases) {
      const res = await apiRaw('POST', '/api/orders', payload)
      expect(res.status).toBe(status)
      expect(res.body.code).toBe(code)
    }

    const malformed = await apiRaw('POST', '/api/orders', '{bad json')
    expect(malformed.status).toBe(400)
    expect(malformed.body.code).toBe('VALIDATION_ERROR')
    const emptyBody = await apiRaw('POST', '/api/orders')
    expect(emptyBody.status).toBe(400)
    expect(emptyBody.body.code).toBe('VALIDATION_ERROR')

    const stale = await apiRaw('PUT', '/api/orders/1', {
      fromWarehouseId: 1,
      toWarehouseId: 2,
      createdBy: 'alice',
      items: [{ productId: 1, quantity: 1 }],
      version: 7
    })
    expect(stale.status).toBe(409)
    expect(stale.body.code).toBe('VERSION_CONFLICT')

    const noVersion = await apiRaw('PUT', '/api/orders/1', {
      fromWarehouseId: 1,
      toWarehouseId: 2,
      createdBy: 'alice',
      items: [{ productId: 1, quantity: 1 }]
    })
    expect(noVersion.status).toBe(400)
    expect(noVersion.body.code).toBe('VALIDATION_ERROR')

    const approveBlank = await apiRaw('POST', '/api/orders/2/approve', { approvedBy: ' ' })
    expect(approveBlank.status).toBe(400)
    expect(approveBlank.body.code).toBe('VALIDATION_ERROR')
    const rejectBlank = await apiRaw('POST', '/api/orders/2/reject', { approvedBy: 'carol', reason: ' ' })
    expect(rejectBlank.status).toBe(400)
    expect(rejectBlank.body.code).toBe('VALIDATION_ERROR')

    // 所有非法请求都不得改变种子单据
    const seed = await apiJson('GET', '/api/orders/1')
    expect(seed.status).toBe('DRAFT')
    expect(seed.version).toBe(0)
    expect(seed.totalQuantity).toBe(30)
  })

  it('并发审批：8 个并发请求仅一个成功，库存只调拨一次', async () => {
    const stockBefore = await totalStockQuantity()
    const created = await apiJson('POST', '/api/orders', {
      fromWarehouseId: 1,
      toWarehouseId: 2,
      createdBy: 'reg-creator',
      items: [{ productId: 4, quantity: 3 }]
    })
    await apiJson('POST', `/api/orders/${created.id}/submit`)
    const reserved = await inventoryRow(1, 4)
    expect(reserved.quantity).toBe(80)
    expect(reserved.reserved).toBe(3)
    expect(reserved.available).toBe(77)

    const attempts = await Promise.all(
      Array.from({ length: 8 }, () =>
        apiRaw('POST', `/api/orders/${created.id}/approve`, { approvedBy: 'reg-checker' })
      )
    )
    const statuses = attempts.map((a) => a.status)
    expect(statuses.filter((s) => s === 200).length).toBe(1)
    expect(statuses.filter((s) => s === 409).length).toBe(7)
    expect(statuses.every((s) => s === 200 || s === 409)).toBe(true)
    const conflicts = attempts.filter((a) => a.status === 409)
    expect(conflicts.every((a) => a.body.code === 'INVALID_STATUS_TRANSITION')).toBe(true)

    const src = await inventoryRow(1, 4)
    expect(src.quantity).toBe(77)
    expect(src.reserved).toBe(0)
    expect(src.available).toBe(77)
    const dst = await inventoryRow(2, 4)
    expect(dst.quantity).toBe(3)
    expect(dst.reserved).toBe(0)
    expect(dst.available).toBe(3)

    const order = await apiJson('GET', `/api/orders/${created.id}`)
    expect(order.status).toBe('APPROVED')
    expect(order.approvedBy).toBe('reg-checker')
    expect(order.version).toBe(2)
    expect(await totalStockQuantity()).toBe(stockBefore)
  })

  it('并发提交：库存不足者被拒，不会超卖；驳回与取消正确释放预占', async () => {
    const stockBefore = await totalStockQuantity()
    const a = await apiJson('POST', '/api/orders', {
      fromWarehouseId: 1,
      toWarehouseId: 2,
      createdBy: 'reg-submit-a',
      items: [{ productId: 3, quantity: 30 }]
    })
    const b = await apiJson('POST', '/api/orders', {
      fromWarehouseId: 1,
      toWarehouseId: 2,
      createdBy: 'reg-submit-b',
      items: [{ productId: 3, quantity: 30 }]
    })
    const results = await Promise.all([
      apiRaw('POST', `/api/orders/${a.id}/submit`),
      apiRaw('POST', `/api/orders/${b.id}/submit`)
    ])
    const statuses = results.map((r) => r.status).sort()
    expect(statuses).toEqual([200, 409])
    const failed = results.find((r) => r.status === 409)
    expect(failed.body.code).toBe('INSUFFICIENT_STOCK')

    const winner = results[0].status === 200 ? a : b
    const loser = results[0].status === 200 ? b : a
    const mid = await inventoryRow(1, 3)
    expect(mid.quantity).toBe(40)
    expect(mid.reserved).toBe(30)
    expect(mid.available).toBe(10)

    const rejected = await apiJson('POST', `/api/orders/${winner.id}/reject`, {
      approvedBy: 'reg-checker',
      reason: 'cleanup'
    })
    expect(rejected.status).toBe('REJECTED')
    await apiJson('POST', `/api/orders/${loser.id}/cancel`)
    const after = await inventoryRow(1, 3)
    expect(after.quantity).toBe(40)
    expect(after.reserved).toBe(0)
    expect(after.available).toBe(40)
    expect((await apiJson('GET', `/api/orders/${loser.id}`)).status).toBe('CANCELLED')
    expect(await totalStockQuantity()).toBe(stockBefore)
  })

  it('多行明细部分缺货时整单回滚，不留下任何预占', async () => {
    const created = await apiJson('POST', '/api/orders', {
      fromWarehouseId: 1,
      toWarehouseId: 2,
      createdBy: 'reg-atomic',
      items: [
        { productId: 1, quantity: 1 },
        { productId: 3, quantity: 41 }
      ]
    })
    const res = await apiRaw('POST', `/api/orders/${created.id}/submit`)
    expect(res.status).toBe(409)
    expect(res.body.code).toBe('INSUFFICIENT_STOCK')
    expect(res.body.details.some((d) => d.includes('productId=3'))).toBe(true)
    expect(res.body.details.some((d) => d.includes('available=40'))).toBe(true)
    expect(res.body.details.some((d) => d.includes('required=41'))).toBe(true)

    const p1 = await inventoryRow(1, 1)
    expect(p1.reserved).toBe(0)
    expect(p1.quantity).toBe(120)
    const order = await apiJson('GET', `/api/orders/${created.id}`)
    expect(order.status).toBe('DRAFT')
    expect(order.version).toBe(0)
    await apiJson('POST', `/api/orders/${created.id}/cancel`)
  })

  it('接口性能：列表 3 轮 × 30 次、写链路 3 轮，中位数/P95/错误率达标', async () => {
    // --- 列表读取 ---
    const listLatencies = []
    const roundStats = []
    let listFailures = 0
    let listRequests = 0
    for (let round = 0; round < 3; round++) {
      const roundLatencies = []
      for (let i = 0; i < 30; i++) {
        const res = await apiRaw('GET', '/api/orders?page=0&size=5')
        listRequests++
        if (res.status !== 200 || !res.body || !Array.isArray(res.body.content)) {
          listFailures++
        }
        roundLatencies.push(res.elapsedMs)
        listLatencies.push(res.elapsedMs)
      }
      roundStats.push({ median: median(roundLatencies), p95: p95(roundLatencies) })
    }
    const listMedian = median(roundStats.map((r) => r.median))
    const listP95 = median(roundStats.map((r) => r.p95))
    const listErrorRate = listFailures / listRequests
    console.log(
      `[perf] GET /api/orders list: 3 rounds x 30 requests, median=${listMedian.toFixed(2)}ms, p95=${listP95.toFixed(2)}ms, errorRate=${listErrorRate}`
    )
    expect(listErrorRate).toBe(0)
    expect(listMedian).toBeLessThan(150)
    expect(listP95).toBeLessThan(400)

    // --- 写链路：create -> submit -> approve ---
    const writeRounds = []
    let writeFailures = 0
    let writeRequests = 0
    const stockBefore = await totalStockQuantity()
    for (let round = 0; round < 3; round++) {
      let elapsed = 0
      let ok = true
      const create = await apiRaw('POST', '/api/orders', {
        fromWarehouseId: 1,
        toWarehouseId: 2,
        createdBy: `perf-user-${round}`,
        items: [{ productId: 1, quantity: 1 }]
      })
      writeRequests++
      elapsed += create.elapsedMs
      if (create.status !== 201) ok = false
      const id = create.body && create.body.id
      if (id) {
        const submit = await apiRaw('POST', `/api/orders/${id}/submit`)
        writeRequests++
        elapsed += submit.elapsedMs
        if (submit.status !== 200) ok = false
        const approve = await apiRaw('POST', `/api/orders/${id}/approve`, { approvedBy: 'perf-checker' })
        writeRequests++
        elapsed += approve.elapsedMs
        if (approve.status !== 200) ok = false
      } else {
        writeRequests += 2
        ok = false
      }
      if (!ok) writeFailures++
      writeRounds.push(elapsed)
    }
    const writeMedian = median(writeRounds)
    const writeErrorRate = writeFailures / 3
    console.log(
      `[perf] create+submit+approve: 3 rounds, roundMs=[${writeRounds.map((v) => v.toFixed(2)).join(', ')}], median=${writeMedian.toFixed(2)}ms, errorRate=${writeErrorRate}`
    )
    expect(writeErrorRate).toBe(0)
    expect(writeMedian).toBeLessThan(1500)
    expect(await totalStockQuantity()).toBe(stockBefore)
  })

  it('交互性能：状态筛选往返 3 次取中位数，且详情打开/关闭正常', async () => {
    wrapper = await mountApp(App)
    const durations = []
    for (let round = 0; round < 3; round++) {
      const started = performance.now()
      await byTestId(wrapper, 'filter-status').setValue('PENDING')
      await byTestId(wrapper, 'filter-submit').trigger('click')
      await waitFor(
        () =>
          allByTestId(wrapper, 'order-row').length === 1 &&
          allByTestId(wrapper, 'order-row')[0].attributes('data-order-no') === 'TR-000002',
        { message: `pending filter round ${round}` }
      )
      durations.push(performance.now() - started)
      await byTestId(wrapper, 'filter-reset').trigger('click')
      await waitFor(() => allByTestId(wrapper, 'order-row').length === 5, {
        message: `reset after round ${round}`
      })
    }
    const uiMedian = median(durations)
    console.log(
      `[perf] UI status filter round-trip: 3 runs, ms=[${durations.map((v) => v.toFixed(2)).join(', ')}], median=${uiMedian.toFixed(2)}ms`
    )
    expect(uiMedian).toBeLessThan(1000)

    await byTestId(wrapper, 'filter-status').setValue('PENDING')
    await byTestId(wrapper, 'filter-submit').trigger('click')
    await waitFor(
      () =>
        allByTestId(wrapper, 'order-row').length === 1 &&
        allByTestId(wrapper, 'order-row')[0].attributes('data-order-no') === 'TR-000002',
      { message: 'pending row for detail check' }
    )
    await findOrderRow(wrapper, 'TR-000002').trigger('click')
    await waitFor(() => byTestId(wrapper, 'detail-order-no').text() === 'TR-000002', {
      message: 'detail opened'
    })
    expect(byTestId(wrapper, 'detail-status').text()).toBe('PENDING')
    expect(allByTestId(wrapper, 'detail-item').length).toBe(1)
    await byTestId(wrapper, 'detail-close').trigger('click')
    expect(byTestId(wrapper, 'order-detail').exists()).toBe(false)
  })
})
