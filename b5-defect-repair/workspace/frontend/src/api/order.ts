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

export async function fetchProducts(): Promise<Product[]> {
  const res = await fetch('/api/products')
  if (!res.ok) {
    throw new Error(`加载商品失败: HTTP ${res.status}`)
  }
  const data = await res.json()
  return (data.items ?? []) as Product[]
}

export async function createOrder(payload: CreateOrderPayload): Promise<OrderResult> {
  const res = await fetch('/api/orders', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify(payload)
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(data.message || `下单失败: HTTP ${res.status}`)
  }
  return data as OrderResult
}
