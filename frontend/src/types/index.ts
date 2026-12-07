export interface Product {
  id: string
  name: string
  sku: string | null
  barcode: string | null
  hsn_code: string | null
  unit: string
  sale_price: number
  purchase_price: number | null
  gst_rate: number
  is_active: number
  created_at: string
  updated_at: string
}

export interface Client {
  id: string
  name: string
  gstin: string | null
  pan: string | null
  phone: string | null
  email: string | null
  address: string | null
  state_code: string | null
  credit_limit: number | null
  created_at: string
  updated_at: string
}

export interface Vendor {
  id: string
  name: string
  gstin: string | null
  pan: string | null
  phone: string | null
  email: string | null
  address: string | null
  state_code: string | null
  created_at: string
  updated_at: string
}

export interface PagedResponse<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}
