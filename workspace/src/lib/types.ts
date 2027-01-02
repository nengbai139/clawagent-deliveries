export type ProductSort = 'id' | 'name' | 'price_asc' | 'price_desc';

export interface ListParams {
  page: number;
  pageSize: number;
  category?: string;
  sort: ProductSort;
}

export interface ProductListItem {
  id: number;
  sku: string;
  name: string;
  category: string;
  priceCents: number;
  stock: number;
  orderCount: number;
  unitsSold: number;
  revenueCents: number;
}

export interface ProductListResponse {
  items: ProductListItem[];
  page: number;
  pageSize: number;
  total: number;
  totalPages: number;
}

export interface OrderLine {
  id: number;
  productId: number;
  productSku: string;
  productName: string;
  quantity: number;
  unitPriceCents: number;
}

export interface RecentOrder {
  id: number;
  orderNo: string;
  customer: string;
  status: string;
  createdAt: string;
  lines: OrderLine[];
}

export interface ProductDetail {
  id: number;
  sku: string;
  name: string;
  category: string;
  priceCents: number;
  stock: number;
  description: string;
  createdAt: string;
  stats: {
    orderCount: number;
    unitsSold: number;
    revenueCents: number;
  };
  recentOrders: RecentOrder[];
}