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

export interface PurchaseItem {
  id: string
  product_id: string | null
  description: string
  hsn_code: string | null
  quantity: number
  unit: string
  unit_price: number
  taxable_value: number
  gst_rate: number
  cgst_amount: number
  sgst_amount: number
  igst_amount: number
  total_amount: number
}

export interface Purchase {
  id: string
  bill_number: string | null
  bill_date: string
  due_date: string | null
  status: 'draft' | 'confirmed' | 'paid' | 'cancelled'
  vendor_id: string | null
  vendor_name: string | null
  subtotal: number
  taxable_value: number
  cgst_amount: number
  sgst_amount: number
  igst_amount: number
  total_amount: number
  paid_amount: number
  created_at: string
  updated_at: string
  items: PurchaseItem[]
}

export interface PaymentAllocation {
  id: string
  invoice_id: string
  invoice_number: string | null
  allocated_amount: number
}

export interface PaymentReceipt {
  id: string
  receipt_date: string
  amount: number
  payment_mode: string
  reference: string | null
  notes: string | null
  client_id: string | null
  client_name: string | null
  allocations: PaymentAllocation[]
  created_at: string
}

export interface OrgProfile {
  org_id: string
  org_name: string
  legal_entity_name: string
  entity_type: string
  pan: string | null
  gstin: string | null
  trade_name: string | null
  state_code: string | null
  branch_name: string
  branch_code: string
  branch_address: string | null
}

export interface AppUser {
  id: string
  name: string
  email: string | null
  phone: string | null
  is_active: number
  role: string | null
  branch_id: string | null
  created_at: string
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
