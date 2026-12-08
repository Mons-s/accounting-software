export interface OrgUser {
  id: string
  name: string
  email: string | null
  role: string
  branch_id: string | null
  branch_name: string | null
  is_active: number
  created_at: string
}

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

export interface StockItem {
  id: string
  warehouse_id: string
  product_id: string
  product_name: string
  sku: string | null
  unit: string
  quantity: number
  updated_at: string
}

export interface Warehouse {
  id: string
  name: string
  branch_id: string
  is_default: number
}

export interface Expense {
  id: string
  expense_date: string
  category: string
  description: string | null
  amount: number
  payment_mode: string
  vendor_id: string | null
  vendor_name: string | null
  reference: string | null
  created_at: string
}

export interface CreditNote {
  id: string
  note_number: string | null
  note_date: string
  reason: string | null
  total_amount: number
  cgst_amount: number
  sgst_amount: number
  igst_amount: number
  client_id: string | null
  client_name: string | null
  original_invoice_id: string | null
  original_invoice_number: string | null
  created_at: string
  updated_at: string
}

export interface FinancialYear {
  id: string
  year_label: string
  start_date: string
  end_date: string
  is_locked: boolean
  created_at: string
}

export interface LedgerAccount {
  id: string
  name: string
  account_type: string
  group_name: string | null
  parent_id: string | null
  opening_balance: number
  is_system: boolean
}

export interface JournalEntryLine {
  id: string
  account_id: string
  debit: number
  credit: number
  narration: string | null
}

export interface JournalEntry {
  id: string
  entry_date: string
  ref_type: string | null
  ref_id: string | null
  narration: string | null
  is_reconciled: boolean
  created_at: string
  lines: JournalEntryLine[]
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
