import { useState, useEffect, useRef } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { Purchase, PurchaseItem, Vendor, Product } from '../types'

interface LineItem {
  product_id: string | null
  description: string
  hsn_code: string
  quantity: number
  unit: string
  unit_price: number
  gst_rate: number
  taxable_value: number
  cgst_amount: number
  sgst_amount: number
  igst_amount: number
  total_amount: number
}

function calcLine(item: Omit<LineItem, 'taxable_value' | 'cgst_amount' | 'sgst_amount' | 'igst_amount' | 'total_amount'>, supplyType: string): LineItem {
  const taxable = Math.round(item.quantity * item.unit_price * 100) / 100
  const gst_amt = Math.round(taxable * item.gst_rate) / 100
  const is_igst = supplyType === 'interstate'
  const cgst = is_igst ? 0 : Math.round(gst_amt / 2 * 100) / 100
  const sgst = cgst
  const igst = is_igst ? gst_amt : 0
  return { ...item, taxable_value: taxable, cgst_amount: cgst, sgst_amount: sgst, igst_amount: igst, total_amount: taxable + gst_amt }
}

function emptyLine(): LineItem {
  return { product_id: null, description: '', hsn_code: '', quantity: 1, unit: 'pcs', unit_price: 0, gst_rate: 18, taxable_value: 0, cgst_amount: 0, sgst_amount: 0, igst_amount: 0, total_amount: 0 }
}

function fmt(n: number) {
  return '₹' + n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

export function PurchaseFormPage() {
  const { id } = useParams<{ id?: string }>()
  const navigate  = useNavigate()
  const isNew     = !id || id === 'new'

  const [purchase, setPurchase] = useState<Purchase | null>(null)
  const [vendorId, setVendorId] = useState<string | null>(null)
  const [vendorSearch, setVendorSearch]   = useState('')
  const [vendorResults, setVendorResults] = useState<Vendor[]>([])
  const [billNumber, setBillNumber] = useState('')
  const [billDate, setBillDate]   = useState(new Date().toISOString().slice(0, 10))
  const [dueDate, setDueDate]     = useState('')
  const [supplyType, setSupplyType] = useState('b2b')
  const [items, setItems]         = useState<LineItem[]>([emptyLine()])
  const [saving, setSaving]       = useState(false)
  const [status, setStatus]       = useState<string | null>(null)
  const vendorTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    if (!isNew && id) {
      api.get<Purchase>(`/purchases/${id}`).then(p => {
        setPurchase(p)
        setVendorId(p.vendor_id)
        setVendorSearch(p.vendor_name || '')
        setBillNumber(p.bill_number || '')
        setBillDate(p.bill_date)
        setDueDate(p.due_date || '')
        setStatus(p.status)
        setItems(p.items.map(it => ({
          product_id: it.product_id, description: it.description,
          hsn_code: it.hsn_code || '', quantity: it.quantity, unit: it.unit,
          unit_price: it.unit_price, gst_rate: it.gst_rate,
          taxable_value: it.taxable_value,
          cgst_amount: it.cgst_amount, sgst_amount: it.sgst_amount, igst_amount: it.igst_amount,
          total_amount: it.total_amount,
        })))
      })
    }
  }, [id, isNew])

  function searchVendors(q: string) {
    setVendorSearch(q)
    setVendorId(null)
    if (vendorTimer.current) clearTimeout(vendorTimer.current)
    if (!q) { setVendorResults([]); return }
    vendorTimer.current = setTimeout(async () => {
      const data = await api.get<Vendor[]>(`/vendors?q=${encodeURIComponent(q)}&limit=8`)
      setVendorResults(Array.isArray(data) ? data : [])
    }, 300)
  }

  function updateLine(idx: number, patch: Partial<LineItem>) {
    setItems(prev => prev.map((it, i) => {
      if (i !== idx) return it
      const merged = { ...it, ...patch }
      return calcLine(merged, supplyType)
    }))
  }

  function selectProduct(idx: number, p: Product) {
    setItems(prev => prev.map((it, i) => {
      if (i !== idx) return it
      const merged = { ...it, product_id: p.id, description: p.name, hsn_code: p.hsn_code || '', unit: p.unit, unit_price: p.sale_price, gst_rate: p.gst_rate }
      return calcLine(merged, supplyType)
    }))
  }

  const subtotal      = items.reduce((s, it) => s + it.taxable_value, 0)
  const cgst_total    = items.reduce((s, it) => s + it.cgst_amount, 0)
  const sgst_total    = items.reduce((s, it) => s + it.sgst_amount, 0)
  const igst_total    = items.reduce((s, it) => s + it.igst_amount, 0)
  const grand_total   = items.reduce((s, it) => s + it.total_amount, 0)

  const isReadOnly = status && status !== 'draft'

  async function save(newStatus?: string) {
    setSaving(true)
    try {
      const payload = {
        vendor_id: vendorId, bill_number: billNumber || null,
        bill_date: billDate, due_date: dueDate || null,
        supply_type: supplyType,
        items: items.map(it => ({ ...it })),
      }
      let saved: Purchase
      if (isNew) {
        saved = await api.post<Purchase>('/purchases', payload)
      } else {
        saved = purchase!
      }
      if (newStatus) {
        saved = await api.patch<Purchase>(`/purchases/${saved.id}/status`, { status: newStatus })
      }
      navigate(`/purchases/${saved.id}`)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="p-6 max-w-5xl mx-auto">
      <div className="flex items-center gap-3 mb-6">
        <button onClick={() => navigate('/purchases')} className="text-slate-400 hover:text-slate-600 text-sm">← Back</button>
        <h1 className="text-xl font-bold text-slate-800">
          {isNew ? 'New Purchase Bill' : purchase?.bill_number || 'Purchase Bill'}
        </h1>
        {status && (
          <span className={`px-2 py-0.5 rounded-full text-xs font-medium capitalize ml-2 ${
            status === 'paid' ? 'bg-green-100 text-green-700' :
            status === 'confirmed' ? 'bg-blue-100 text-blue-700' :
            status === 'cancelled' ? 'bg-red-100 text-red-600' :
            'bg-slate-100 text-slate-600'
          }`}>{status}</span>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Main form */}
        <div className="lg:col-span-2 space-y-4">
          {/* Vendor */}
          <div className="bg-white rounded-xl border border-slate-100 p-4 shadow-sm">
            <div className="text-xs font-semibold text-slate-500 uppercase mb-3">Vendor</div>
            <div className="relative">
              <input
                type="text" placeholder="Search vendor…" value={vendorSearch}
                disabled={!!isReadOnly}
                onChange={e => searchVendors(e.target.value)}
                className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full disabled:bg-slate-50"
              />
              {vendorResults.length > 0 && (
                <div className="absolute z-10 mt-1 bg-white border border-slate-200 rounded-lg shadow-lg w-full max-h-48 overflow-y-auto">
                  {vendorResults.map(v => (
                    <button key={v.id} className="w-full text-left px-3 py-2 text-sm hover:bg-slate-50"
                      onClick={() => { setVendorId(v.id); setVendorSearch(v.name); setVendorResults([]) }}>
                      <span className="font-medium">{v.name}</span>
                      {v.gstin && <span className="text-slate-400 ml-2 text-xs">{v.gstin}</span>}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Bill details */}
          <div className="bg-white rounded-xl border border-slate-100 p-4 shadow-sm">
            <div className="text-xs font-semibold text-slate-500 uppercase mb-3">Bill Details</div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs text-slate-500 mb-1 block">Bill Number</label>
                <input type="text" value={billNumber} disabled={!!isReadOnly}
                  onChange={e => setBillNumber(e.target.value)}
                  className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full disabled:bg-slate-50" />
              </div>
              <div>
                <label className="text-xs text-slate-500 mb-1 block">Supply Type</label>
                <select value={supplyType} disabled={!!isReadOnly}
                  onChange={e => setSupplyType(e.target.value)}
                  className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full disabled:bg-slate-50">
                  <option value="b2b">B2B (Intra-state)</option>
                  <option value="interstate">Interstate (IGST)</option>
                </select>
              </div>
              <div>
                <label className="text-xs text-slate-500 mb-1 block">Bill Date</label>
                <input type="date" value={billDate} disabled={!!isReadOnly}
                  onChange={e => setBillDate(e.target.value)}
                  className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full disabled:bg-slate-50" />
              </div>
              <div>
                <label className="text-xs text-slate-500 mb-1 block">Due Date</label>
                <input type="date" value={dueDate} disabled={!!isReadOnly}
                  onChange={e => setDueDate(e.target.value)}
                  className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full disabled:bg-slate-50" />
              </div>
            </div>
          </div>

          {/* Items */}
          <div className="bg-white rounded-xl border border-slate-100 p-4 shadow-sm">
            <div className="text-xs font-semibold text-slate-500 uppercase mb-3">Items</div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-xs text-slate-500 border-b border-slate-100">
                    <th className="text-left pb-2 w-40">Item</th>
                    <th className="text-right pb-2 w-16">Qty</th>
                    <th className="text-right pb-2 w-24">Price</th>
                    <th className="text-right pb-2 w-14">GST%</th>
                    <th className="text-right pb-2 w-24">Total</th>
                    {!isReadOnly && <th className="pb-2 w-8"></th>}
                  </tr>
                </thead>
                <tbody>
                  {items.map((it, idx) => (
                    <ItemRow key={idx} item={it} readOnly={!!isReadOnly}
                      onUpdate={patch => updateLine(idx, patch)}
                      onProductSelect={p => selectProduct(idx, p)}
                      onRemove={() => setItems(prev => prev.filter((_, i) => i !== idx))}
                      supplyType={supplyType}
                    />
                  ))}
                </tbody>
              </table>
            </div>
            {!isReadOnly && (
              <button onClick={() => setItems(prev => [...prev, emptyLine()])}
                className="mt-3 text-indigo-600 text-sm font-medium hover:text-indigo-800">
                + Add Item
              </button>
            )}
          </div>
        </div>

        {/* Summary sidebar */}
        <div className="space-y-4">
          <div className="bg-white rounded-xl border border-slate-100 p-4 shadow-sm">
            <div className="text-xs font-semibold text-slate-500 uppercase mb-3">Summary</div>
            <div className="space-y-2 text-sm">
              <div className="flex justify-between"><span className="text-slate-500">Subtotal</span><span>{fmt(subtotal)}</span></div>
              {cgst_total > 0 && <div className="flex justify-between"><span className="text-slate-500">CGST</span><span>{fmt(cgst_total)}</span></div>}
              {sgst_total > 0 && <div className="flex justify-between"><span className="text-slate-500">SGST</span><span>{fmt(sgst_total)}</span></div>}
              {igst_total > 0 && <div className="flex justify-between"><span className="text-slate-500">IGST</span><span>{fmt(igst_total)}</span></div>}
              <div className="flex justify-between font-bold text-base pt-2 border-t border-slate-100">
                <span>Total</span><span>{fmt(grand_total)}</span>
              </div>
            </div>
          </div>

          {!isReadOnly && (
            <div className="space-y-2">
              <button disabled={saving} onClick={() => save()}
                className="w-full bg-slate-600 text-white py-2 rounded-lg text-sm font-medium hover:bg-slate-700 disabled:opacity-50">
                {saving ? 'Saving…' : 'Save Draft'}
              </button>
              <button disabled={saving} onClick={() => save('confirmed')}
                className="w-full bg-indigo-600 text-white py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50">
                Confirm Bill
              </button>
            </div>
          )}

          {status === 'confirmed' && !isReadOnly && (
            <button disabled={saving} onClick={() => save('paid')}
              className="w-full bg-green-600 text-white py-2 rounded-lg text-sm font-medium hover:bg-green-700 disabled:opacity-50">
              Mark Paid
            </button>
          )}
        </div>
      </div>
    </div>
  )
}

function ItemRow({ item, readOnly, onUpdate, onProductSelect, onRemove, supplyType }: {
  item: LineItem
  readOnly: boolean
  onUpdate: (patch: Partial<LineItem>) => void
  onProductSelect: (p: Product) => void
  onRemove: () => void
  supplyType: string
}) {
  const [prodSearch, setProdSearch] = useState(item.description)
  const [prodResults, setProdResults] = useState<Product[]>([])
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)

  function searchProducts(q: string) {
    setProdSearch(q)
    onUpdate({ description: q, product_id: null })
    if (timer.current) clearTimeout(timer.current)
    if (!q) { setProdResults([]); return }
    timer.current = setTimeout(async () => {
      const data = await api.get<Product[]>(`/products?q=${encodeURIComponent(q)}&active=1&limit=8`)
      setProdResults(Array.isArray(data) ? data : [])
    }, 300)
  }

  return (
    <tr className="border-b border-slate-50">
      <td className="py-1 pr-2">
        <div className="relative">
          <input type="text" value={prodSearch} disabled={readOnly}
            onChange={e => searchProducts(e.target.value)}
            className="border border-slate-200 rounded px-2 py-1 text-xs w-full disabled:bg-slate-50" placeholder="Description" />
          {prodResults.length > 0 && (
            <div className="absolute z-10 mt-0.5 bg-white border border-slate-200 rounded shadow-lg w-56 max-h-40 overflow-y-auto">
              {prodResults.map(p => (
                <button key={p.id} className="w-full text-left px-2 py-1 text-xs hover:bg-slate-50"
                  onClick={() => { onProductSelect(p); setProdSearch(p.name); setProdResults([]) }}>
                  {p.name} <span className="text-slate-400">₹{p.sale_price}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      </td>
      <td className="py-1 pr-2">
        <input type="number" min="0" step="0.001" value={item.quantity} disabled={readOnly}
          onChange={e => onUpdate({ quantity: parseFloat(e.target.value) || 0 })}
          className="border border-slate-200 rounded px-2 py-1 text-xs w-16 text-right disabled:bg-slate-50" />
      </td>
      <td className="py-1 pr-2">
        <input type="number" min="0" step="0.01" value={item.unit_price} disabled={readOnly}
          onChange={e => onUpdate({ unit_price: parseFloat(e.target.value) || 0 })}
          className="border border-slate-200 rounded px-2 py-1 text-xs w-24 text-right disabled:bg-slate-50" />
      </td>
      <td className="py-1 pr-2">
        <select value={item.gst_rate} disabled={readOnly}
          onChange={e => onUpdate({ gst_rate: parseFloat(e.target.value) })}
          className="border border-slate-200 rounded px-1 py-1 text-xs w-14 disabled:bg-slate-50">
          {[0, 5, 12, 18, 28].map(r => <option key={r} value={r}>{r}%</option>)}
        </select>
      </td>
      <td className="py-1 pr-2 text-right text-xs font-medium">
        {item.total_amount > 0 ? '₹' + item.total_amount.toFixed(2) : '—'}
      </td>
      {!readOnly && (
        <td className="py-1">
          <button onClick={onRemove} className="text-red-400 hover:text-red-600 text-xs px-1">×</button>
        </td>
      )}
    </tr>
  )
}
