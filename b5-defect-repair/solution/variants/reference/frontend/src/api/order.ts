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

export class ApiError extends Error {
  status: number
  code: string
  stockAfter?: number

  constructor(status: number, code: string, message: string, stockAfter?: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.stockAfter = stockAfter
  }
}

export interface CreateOrderOptions {
  idempotencyKey?: string
  timeoutMs?: number
  maxAttempts?: number
}

const DEFAULT_TIMEOUT_MS = 1500
const DEFAULT_MAX_ATTEMPTS = 2

export function newIdempotencyKey(): string {
  const cryptoObj = (globalThis as any).crypto
  if (cryptoObj && typeof cryptoObj.randomUUID === 'function') {
    return cryptoObj.randomUUID()
  }
  return `req-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`
}

export async function fetchProducts(): Promise<Product[]> {
  const res = await fetch('/api/products')
  if (!res.ok) {
    throw new Error(`加载商品失败: HTTP ${res.status}`)
  }
  const data = await res.json()
  return (data.items ?? []) as Product[]
}

export async function createOrder(
  payload: CreateOrderPayload,
  options: CreateOrderOptions = {}
): Promise<OrderResult> {
  const key = options.idempotencyKey ?? newIdempotencyKey()
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS
  const maxAttempts = Math.max(1, options.maxAttempts ?? DEFAULT_MAX_ATTEMPTS)
  let lastError: unknown

  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), timeoutMs)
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
      clearTimeout(timer)
      const data = await res.json().catch(() => ({}))
      if (res.ok) {
        return data as OrderResult
      }
      const err = new ApiError(
        res.status,
        data.code || 'http_error',
        data.message || `下单失败: HTTP ${res.status}`,
        typeof data.stockAfter === 'number' ? data.stockAfter : undefined
      )
      if (res.status >= 500 && attempt < maxAttempts) {
        lastError = err
        continue
      }
      throw err
    } catch (e: any) {
      clearTimeout(timer)
      if (e instanceof ApiError) {
        throw e
      }
      lastError = e
      if (attempt < maxAttempts) {
        // 同一幂等键重试，避免网络抖动造成重复下单
        continue
      }
      const aborted = e?.name === 'AbortError'
      throw new Error(aborted ? '下单请求超时，请重试' : (e?.message || '网络异常，请重试'))
    }
  }
  throw lastError instanceof Error ? lastError : new Error('下单失败')
}
