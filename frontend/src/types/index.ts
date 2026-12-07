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

export interface InvoiceItem {
  id: string
  product_id: string | null
  description: string
  hsn_code: string | null
  quantity: number
  unit: string
  unit_price: number
  discount_pct: number
  taxable_value: number
  gst_rate: number
  cgst_rate: number
  sgst_rate: number
  igst_rate: number
  cgst_amount: number
  sgst_amount: number
  igst_amount: number
  total_amount: number
  sort_order: number
}

export interface Invoice {
  id: string
  invoice_number: string | null
  invoice_date: string
  due_date: string | null
  status: 'draft' | 'confirmed' | 'paid' | 'cancelled'
  supply_type: string
  client_id: string | null
  client_name: string | null
  subtotal: number
  discount_amount: number
  taxable_value: number
  cgst_amount: number
  sgst_amount: number
  igst_amount: number
  round_off: number
  total_amount: number
  paid_amount: number
  notes: string | null
  created_at: string
  updated_at: string
  items: InvoiceItem[]
}
