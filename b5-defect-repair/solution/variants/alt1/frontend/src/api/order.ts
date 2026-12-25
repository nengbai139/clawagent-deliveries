export interface Product {
  id: number
  sku: string
  name: string
  priceCents: number
  stock: number
  updatedAt?: string
}

export interface CreateOrderPayload {
  productId: number
  quantity: number
  remark?: string
}

export interface OrderResult {
  orderId?: number
  orderNo?: string
  productId?: number
  quantity?: number
  unitPriceCents?: number
  amountCents?: number
  stockAfter?: number
  status?: string
  idempotentReplay?: boolean
}

export class OrderApiError extends Error {
  status: number
  code: string
  stockAfter?: number

  constructor(status: number, code: string, message: string, stockAfter?: number) {
    super(message)
    this.name = 'OrderApiError'
    this.status = status
    this.code = code
    this.stockAfter = stockAfter
  }
}

const REQUEST_TIMEOUT_MS = 2000
let keySequence = 0

export function makeRequestKey(): string {
  keySequence += 1
  return `alt1-${Date.now().toString(36)}-${keySequence}`
}

export async function fetchProducts(): Promise<Product[]> {
  const res = await fetch('/api/products')
  if (!res.ok) {
    throw new Error(`加载商品失败: HTTP ${res.status}`)
  }
  const data = await res.json()
  return (data.items ?? []) as Product[]
}

async function postOrderOnce(payload: CreateOrderPayload, key: string): Promise<OrderResult> {
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS)
  try {
    const res = await fetch('/api/orders', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Idempotency-Key': key
      },
      body: JSON.stringify(payload),
      signal: controller.signal
    })
    const data = await res.json().catch(() => ({}))
    if (res.ok) {
      return data as OrderResult
    }
    throw new OrderApiError(
      res.status,
      data.code || 'http_error',
      data.message || `下单失败: HTTP ${res.status}`,
      typeof data.stockAfter === 'number' ? data.stockAfter : undefined
    )
  } finally {
    clearTimeout(timeout)
  }
}

export async function createOrder(
  payload: CreateOrderPayload,
  key: string = makeRequestKey()
): Promise<OrderResult> {
  try {
    return await postOrderOnce(payload, key)
  } catch (e: any) {
    if (e instanceof OrderApiError && e.status < 500) {
      throw e
    }
    // 超时 / 网络错误 / 5xx：复用同一个幂等键重试一次
    return await postOrderOnce(payload, key)
  }
}
