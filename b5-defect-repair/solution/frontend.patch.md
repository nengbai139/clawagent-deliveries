# 前端参考解（`solution/frontend.patch`）

修复目标：D3 以后端 `stockAfter` 为准、D6 幂等键 / 超时 / 重试 / 重复点击合并、D7 取消乐观更新并在失败时保持/校正为服务端库存。

## 应用方式

```bash
cd workspace
patch -p1 < ../solution/frontend.patch
# 或：bash solution/apply.sh reference workspace
```

改动文件：

| 文件 | 改动 |
|---|---|
| `frontend/src/api/order.ts` | 每次提交生成 `Idempotency-Key`；`AbortController` 1500ms 超时；超时/网络错误/5xx 用同一键重试一次；`ApiError` 携带 `status/code/stockAfter` |
| `frontend/src/components/OrderPanel.vue` | 去掉立即 `emit('deduct')`；提交中 `submitting` 守卫 + 按钮 `disabled`；`await` 响应后用 `stockAfter` 发 `stock-sync`；校验 1..999 整数 |
| `frontend/src/App.vue` | 去掉乐观扣减处理器，改为 `applyStockSync(productId, stock)` 以权威值覆盖 |

## 关键实现

### 1) 幂等键 + 超时 + 重试（`api/order.ts`）

```ts
export async function createOrder(payload: CreateOrderPayload, options: CreateOrderOptions = {}): Promise<OrderResult> {
  const key = options.idempotencyKey ?? newIdempotencyKey()
  const timeoutMs = options.timeoutMs ?? 1500
  const maxAttempts = Math.max(1, options.maxAttempts ?? 2)
  let lastError: unknown
  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), timeoutMs)
    try {
      const res = await fetch('/api/orders', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key },
        body: JSON.stringify(payload),
        signal: controller.signal
      })
      clearTimeout(timer)
      const data = await res.json().catch(() => ({}))
      if (res.ok) return data as OrderResult
      const err = new ApiError(res.status, data.code || 'http_error', data.message || `下单失败: HTTP ${res.status}`,
        typeof data.stockAfter === 'number' ? data.stockAfter : undefined)
      if (res.status >= 500 && attempt < maxAttempts) { lastError = err; continue }
      throw err
    } catch (e: any) {
      clearTimeout(timer)
      if (e instanceof ApiError) throw e
      lastError = e
      if (attempt < maxAttempts) continue // 同一幂等键重试
      throw new Error(e?.name === 'AbortError' ? '下单请求超时，请重试' : (e?.message || '网络异常，请重试'))
    }
  }
  throw lastError instanceof Error ? lastError : new Error('下单失败')
}
```

### 2) 等待后端后用权威库存覆盖（`OrderPanel.vue`）

```ts
async function submit() {
  if (submitting.value) return
  const qty = Number(quantity.value)
  if (!Number.isInteger(qty) || qty < 1 || qty > 999) { /* error 提示 */ return }
  submitting.value = true
  try {
    const result = await createOrder({ productId: props.product.id, quantity: qty })
    if (typeof result.stockAfter === 'number') emit('stock-sync', props.product.id, result.stockAfter)
    message.value = `下单成功：${result.orderNo ?? ''}`
    messageKind.value = 'success'
  } catch (e: any) {
    if (typeof e?.stockAfter === 'number') emit('stock-sync', props.product.id, e.stockAfter)
    message.value = e?.message || '下单失败'
    messageKind.value = 'error'
  } finally {
    submitting.value = false
  }
}
```

- `submit-btn` 提交中 `:disabled="submitting"`，且 `submit()` 入口同步守卫 ⇒ 在途重复点击只产生 1 次 `POST`。
- `stock-sync` 只接受服务端返回值，页面不会出现负数库存。

## 备选实现（verifier 同样通过）

- **alt1**：不发送 `stock-sync`，提交结束后 `emit('refresh')` 重新拉取 `GET /api/products`；按钮不禁用但入口 `inFlight` 守卫；`AbortController` 2000ms + 重试。
- **alt2**：`AbortSignal.timeout(2000)` + 重试；状态集中在一个 `state` 对象；事件名 `update-stock`。
