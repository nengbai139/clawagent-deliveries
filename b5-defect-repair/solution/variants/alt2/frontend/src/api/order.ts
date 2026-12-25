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

export class OrderFailure extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public stockAfter?: number
  ) {
    super(message)
    this.name = 'OrderFailure'
  }
}

const REQUEST_TIMEOUT_MS = 2000

export async function fetchProducts(): Promise<Product[]> {
  const res = await fetch('/api/products')
  if (!res.ok) {
    throw new Error(`加载商品失败: HTTP ${res.status}`)
  }
  const data = await res.json()
  return (data.items ?? []) as Product[]
}

async function requestOnce(payload: CreateOrderPayload, key: string): Promise<OrderResult> {
  const res = await fetch('/api/orders', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Idempotency-Key': key
    },
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS)
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new OrderFailure(
      res.status,
      data.code || 'http_error',
      data.message || `下单失败: HTTP ${res.status}`,
      typeof data.stockAfter === 'number' ? data.stockAfter : undefined
    )
  }
  return data as OrderResult
}

export async function createOrder(payload: CreateOrderPayload): Promise<OrderResult> {
  const key = crypto.randomUUID()
  try {
    return await requestOnce(payload, key)
  } catch (e: any) {
    if (e instanceof OrderFailure && e.status < 500) {
      throw e
    }
    // 网络错误 / 超时 / 5xx：同一幂等键重试一次
    return await requestOnce(payload, key)
  }
}
