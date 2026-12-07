import { useState, useEffect, useCallback } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api } from '../lib/api'
import { Client, Invoice, Product } from '../types'
import { getUser } from '../lib/auth'

interface LineItem {
  product_id: string | null
  description: string
  hsn_code: string
  quantity: number
  unit: string
  unit_price: number
  discount_pct: number
  gst_rate: number
}

const EMPTY_LINE: LineItem = {
  product_id: null, description: '', hsn_code: '', quantity: 1,
  unit: 'pcs', unit_price: 0, discount_pct: 0, gst_rate: 18,
}

const GST_RATES = [0, 5, 12, 18, 28]
const UNITS = ['pcs', 'kg', 'g', 'l', 'ml', 'm', 'cm', 'box', 'dozen', 'set', 'pair']

function fmt(n: number) {
  return '₹' + n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function calcLine(item: LineItem) {
  const gross    = item.quantity * item.unit_price
  const disc     = gross * item.discount_pct / 100
  const taxable  = gross - disc
  const gst      = taxable * item.gst_rate / 100
  return { gross, disc, taxable, gst, total: taxable + gst }
}

export function InvoiceFormPage() {
  const { id }   = useParams<{ id?: string }>()
  const navigate = useNavigate()
  const user     = getUser()
  const isNew    = !id

  const [invoice, setInvoice]       = useState<Invoice | null>(null)
  const [loading, setLoading]       = useState(!isNew)
  const [saving, setSaving]         = useState(false)
  const [error, setError]           = useState('')

  // form state
  const [clientId, setClientId]     = useState<string>('')
  const [clientSearch, setClientSearch] = useState('')
  const [clients, setClients]       = useState<Client[]>([])
  const [showClients, setShowClients] = useState(false)
  const [invoiceDate, setInvoiceDate] = useState(new Date().toISOString().slice(0, 10))
  const [dueDate, setDueDate]       = useState('')
  const [notes, setNotes]           = useState('')
  const [items, setItems]           = useState<LineItem[]>([{ ...EMPTY_LINE }])

  // product search per line
  const [productSearch, setProductSearch] = useState<string[]>([''])
  const [productResults, setProductResults] = useState<Product[][]>([[]])
  const [showProducts, setShowProducts] = useState<boolean[]>([false])

  const readOnly = invoice ? invoice.status !== 'draft' : false

  // Load existing invoice
  useEffect(() => {
    if (!id) return
    setLoading(true)
    api.get<Invoice>(`/invoices/${id}`)
      .then(inv => {
        setInvoice(inv)
        setClientId(inv.client_id ?? '')
        setClientSearch(inv.client_name ?? '')
        setInvoiceDate(inv.invoice_date)
        setDueDate(inv.due_date ?? '')
        setNotes(inv.notes ?? '')
        const mapped: LineItem[] = inv.items.map(it => ({
          product_id:   it.product_id,
          description:  it.description,
          hsn_code:     it.hsn_code ?? '',
          quantity:     it.quantity,
          unit:         it.unit,
          unit_price:   it.unit_price,
          discount_pct: it.discount_pct,
          gst_rate:     it.gst_rate,
        }))
        setItems(mapped)
        setProductSearch(mapped.map(m => m.description))
        setProductResults(mapped.map(() => []))
        setShowProducts(mapped.map(() => false))
      })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [id])

  // Client search
  useEffect(() => {
    if (!clientSearch.trim()) { setClients([]); return }
    const t = setTimeout(() => {
      api.get<{ items: Client[] }>(`/clients?q=${encodeURIComponent(clientSearch)}&page_size=10`)
        .then(d => setClients(d.items))
        .catch(() => {})
    }, 250)
    return () => clearTimeout(t)
  }, [clientSearch])

  // Product search per line
  const searchProduct = useCallback((idx: number, q: string) => {
    const copy = [...productSearch]; copy[idx] = q; setProductSearch(copy)
    if (!q.trim()) {
      const r = [...productResults]; r[idx] = []; setProductResults(r)
      return
    }
    setTimeout(() => {
      api.get<{ items: Product[] }>(`/products?q=${encodeURIComponent(q)}&page_size=8&active=1`)
        .then(d => {
          const r = [...productResults]; r[idx] = d.items; setProductResults(r)
          const s = [...showProducts]; s[idx] = true; setShowProducts(s)
        })
        .catch(() => {})
    }, 250)
  }, [productSearch, productResults, showProducts])

  function pickProduct(idx: number, p: Product) {
    const copy = items.map((it, i) => i === idx
      ? { ...it, product_id: p.id, description: p.name, hsn_code: p.hsn_code ?? '',
          unit: p.unit, unit_price: p.sale_price, gst_rate: p.gst_rate }
      : it
    )
    setItems(copy)
    const ps = [...productSearch]; ps[idx] = p.name; setProductSearch(ps)
    const sp = [...showProducts]; sp[idx] = false; setShowProducts(sp)
  }

  function updateLine(idx: number, field: keyof LineItem, value: string | number | null) {
    setItems(prev => prev.map((it, i) => i === idx ? { ...it, [field]: value } : it))
  }

  function addLine() {
    setItems(prev => [...prev, { ...EMPTY_LINE }])
    setProductSearch(prev => [...prev, ''])
    setProductResults(prev => [...prev, []])
    setShowProducts(prev => [...prev, false])
  }

  function removeLine(idx: number) {
    if (items.length === 1) return
    setItems(prev => prev.filter((_, i) => i !== idx))
    setProductSearch(prev => prev.filter((_, i) => i !== idx))
    setProductResults(prev => prev.filter((_, i) => i !== idx))
    setShowProducts(prev => prev.filter((_, i) => i !== idx))
  }

  // Totals
  const lines = items.map(calcLine)
  const subtotal      = lines.reduce((s, l) => s + l.gross, 0)
  const discountTotal = lines.reduce((s, l) => s + l.disc, 0)
  const taxableTotal  = lines.reduce((s, l) => s + l.taxable, 0)
  const gstTotal      = lines.reduce((s, l) => s + l.gst, 0)
  const grand         = taxableTotal + gstTotal
  const roundOff      = Math.round(grand) - grand
  const total         = grand + roundOff

  async function save(confirm = false) {
    if (items.some(it => !it.description.trim())) {
      setError('All line items must have a description.'); return
    }
    setSaving(true); setError('')
    try {
      const payload = {
        client_id:    clientId || null,
        invoice_date: invoiceDate,
        due_date:     dueDate || null,
        notes:        notes || null,
        supply_type:  'b2c',
        items: items.map(it => ({
          product_id:   it.product_id,
          description:  it.description,
          hsn_code:     it.hsn_code || null,
          quantity:     it.quantity,
          unit:         it.unit,
          unit_price:   it.unit_price,
          discount_pct: it.discount_pct,
          gst_rate:     it.gst_rate,
        })),
      }

      let saved: Invoice
      if (isNew) {
        saved = await api.post<Invoice>('/invoices', payload)
      } else {
        saved = await api.put<Invoice>(`/invoices/${id}`, payload)
      }

      if (confirm) {
        saved = await api.patch<Invoice>(`/invoices/${saved.id}/status`, { status: 'confirmed' })
      }

      navigate(`/invoices/${saved.id}`)
    } catch (e: any) {
      setError(e.message)
    } finally {
      setSaving(false)
    }
  }

  async function changeStatus(newStatus: string) {
    if (!id) return
    setSaving(true); setError('')
    try {
      await api.patch(`/invoices/${id}/status`, { status: newStatus })
      navigate('/invoices')
    } catch (e: any) {
      setError(e.message)
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <div className="p-8 text-slate-500">Loading…</div>

  return (
    <div className="p-6 max-w-5xl mx-auto">
      {/* Header */}
      <div className="flex items-center gap-3 mb-6">
        <button onClick={() => navigate('/invoices')} className="text-slate-400 hover:text-slate-600">
          <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
          </svg>
        </button>
        <div>
          <h1 className="text-xl font-bold text-slate-800">
            {isNew ? 'New Invoice' : (invoice?.invoice_number ?? 'Draft Invoice')}
          </h1>
          {invoice && (
            <span className={`text-xs font-medium px-2 py-0.5 rounded-full capitalize ${
              { draft: 'bg-slate-100 text-slate-600', confirmed: 'bg-blue-100 text-blue-700',
                paid: 'bg-green-100 text-green-700', cancelled: 'bg-red-100 text-red-600' }[invoice.status] ?? ''
            }`}>
              {invoice.status}
            </span>
          )}
        </div>
      </div>

      {error && (
        <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 text-sm rounded-lg">{error}</div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Main form */}
        <div className="lg:col-span-2 space-y-5">

          {/* Client + Dates */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-5">
            <h2 className="text-sm font-semibold text-slate-700 mb-4">Invoice Details</h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {/* Client search */}
              <div className="relative sm:col-span-2">
                <label className="block text-xs font-medium text-slate-600 mb-1">Client (optional)</label>
                <input
                  type="text"
                  placeholder="Search client by name…"
                  value={clientSearch}
                  disabled={readOnly}
                  onChange={e => { setClientSearch(e.target.value); setClientId(''); setShowClients(true) }}
                  onFocus={() => setShowClients(true)}
                  className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-slate-50"
                />
                {showClients && clients.length > 0 && (
                  <div className="absolute z-20 top-full left-0 right-0 mt-1 bg-white border border-slate-200 rounded-lg shadow-lg max-h-48 overflow-y-auto">
                    <button
                      className="w-full text-left px-3 py-2 text-sm text-slate-500 hover:bg-slate-50 border-b border-slate-100"
                      onClick={() => { setClientId(''); setClientSearch(''); setShowClients(false) }}
                    >
                      Walk-in Customer (no client)
                    </button>
                    {clients.map(c => (
                      <button
                        key={c.id}
                        className="w-full text-left px-3 py-2 text-sm text-slate-700 hover:bg-indigo-50"
                        onClick={() => { setClientId(c.id); setClientSearch(c.name); setShowClients(false) }}
                      >
                        {c.name}
                        {c.phone && <span className="text-slate-400 ml-2 text-xs">{c.phone}</span>}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Invoice Date</label>
                <input
                  type="date"
                  value={invoiceDate}
                  disabled={readOnly}
                  onChange={e => setInvoiceDate(e.target.value)}
                  className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-slate-50"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Due Date (optional)</label>
                <input
                  type="date"
                  value={dueDate}
                  disabled={readOnly}
                  onChange={e => setDueDate(e.target.value)}
                  className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-slate-50"
                />
              </div>
            </div>
          </div>

          {/* Line items */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-5">
            <h2 className="text-sm font-semibold text-slate-700 mb-4">Items</h2>
            <div className="space-y-3">
              {items.map((item, idx) => {
                const lc = calcLine(item)
                return (
                  <div key={idx} className="border border-slate-100 rounded-lg p-3 bg-slate-50">
                    {/* Product search */}
                    <div className="relative mb-2">
                      <input
                        type="text"
                        placeholder="Product name or search…"
                        value={productSearch[idx] ?? item.description}
                        disabled={readOnly}
                        onChange={e => { searchProduct(idx, e.target.value); updateLine(idx, 'description', e.target.value); updateLine(idx, 'product_id', null) }}
                        className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 bg-white disabled:bg-slate-50"
                      />
                      {showProducts[idx] && productResults[idx]?.length > 0 && (
                        <div className="absolute z-20 top-full left-0 right-0 mt-1 bg-white border border-slate-200 rounded-lg shadow-lg max-h-40 overflow-y-auto">
                          {productResults[idx].map(p => (
                            <button
                              key={p.id}
                              className="w-full text-left px-3 py-2 text-sm text-slate-700 hover:bg-indigo-50 flex justify-between"
                              onClick={() => pickProduct(idx, p)}
                            >
                              <span>{p.name}</span>
                              <span className="text-slate-400">₹{p.sale_price}</span>
                            </button>
                          ))}
                        </div>
                      )}
                    </div>

                    <div className="grid grid-cols-5 gap-2 text-sm">
                      <div>
                        <label className="block text-xs text-slate-500 mb-0.5">Qty</label>
                        <input
                          type="number" min="0.01" step="0.01"
                          value={item.quantity}
                          disabled={readOnly}
                          onChange={e => updateLine(idx, 'quantity', parseFloat(e.target.value) || 0)}
                          className="w-full px-2 py-1.5 border border-slate-200 rounded focus:outline-none focus:ring-1 focus:ring-indigo-500 disabled:bg-slate-50"
                        />
                      </div>
                      <div>
                        <label className="block text-xs text-slate-500 mb-0.5">Unit</label>
                        <select
                          value={item.unit}
                          disabled={readOnly}
                          onChange={e => updateLine(idx, 'unit', e.target.value)}
                          className="w-full px-2 py-1.5 border border-slate-200 rounded focus:outline-none focus:ring-1 focus:ring-indigo-500 disabled:bg-slate-50"
                        >
                          {UNITS.map(u => <option key={u}>{u}</option>)}
                        </select>
                      </div>
                      <div>
                        <label className="block text-xs text-slate-500 mb-0.5">Price ₹</label>
                        <input
                          type="number" min="0" step="0.01"
                          value={item.unit_price}
                          disabled={readOnly}
                          onChange={e => updateLine(idx, 'unit_price', parseFloat(e.target.value) || 0)}
                          className="w-full px-2 py-1.5 border border-slate-200 rounded focus:outline-none focus:ring-1 focus:ring-indigo-500 disabled:bg-slate-50"
                        />
                      </div>
                      <div>
                        <label className="block text-xs text-slate-500 mb-0.5">Disc %</label>
                        <input
                          type="number" min="0" max="100" step="0.01"
                          value={item.discount_pct}
                          disabled={readOnly}
                          onChange={e => updateLine(idx, 'discount_pct', parseFloat(e.target.value) || 0)}
                          className="w-full px-2 py-1.5 border border-slate-200 rounded focus:outline-none focus:ring-1 focus:ring-indigo-500 disabled:bg-slate-50"
                        />
                      </div>
                      <div>
                        <label className="block text-xs text-slate-500 mb-0.5">GST %</label>
                        <select
                          value={item.gst_rate}
                          disabled={readOnly}
                          onChange={e => updateLine(idx, 'gst_rate', parseFloat(e.target.value))}
                          className="w-full px-2 py-1.5 border border-slate-200 rounded focus:outline-none focus:ring-1 focus:ring-indigo-500 disabled:bg-slate-50"
                        >
                          {GST_RATES.map(r => <option key={r} value={r}>{r}%</option>)}
                        </select>
                      </div>
                    </div>

                    <div className="flex items-center justify-between mt-2">
                      <span className="text-xs text-slate-500">
                        Taxable: {fmt(lc.taxable)} | GST: {fmt(lc.gst)}
                      </span>
                      <div className="flex items-center gap-3">
                        <span className="text-sm font-semibold text-slate-800">{fmt(lc.total)}</span>
                        {!readOnly && items.length > 1 && (
                          <button onClick={() => removeLine(idx)} className="text-red-400 hover:text-red-600">
                            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                            </svg>
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>

            {!readOnly && (
              <button
                onClick={addLine}
                className="mt-3 w-full py-2 text-sm text-indigo-600 border border-dashed border-indigo-200 rounded-lg hover:bg-indigo-50 transition-colors"
              >
                + Add Line
              </button>
            )}
          </div>

          {/* Notes */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-5">
            <label className="block text-xs font-medium text-slate-600 mb-1">Notes (optional)</label>
            <textarea
              rows={3}
              value={notes}
              disabled={readOnly}
              onChange={e => setNotes(e.target.value)}
              placeholder="Thank you for your business."
              className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-slate-50 resize-none"
            />
          </div>
        </div>

        {/* Summary sidebar */}
        <div className="space-y-5">
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-5 sticky top-6">
            <h2 className="text-sm font-semibold text-slate-700 mb-4">Summary</h2>
            <div className="space-y-2 text-sm">
              <div className="flex justify-between text-slate-600">
                <span>Subtotal</span><span>{fmt(subtotal)}</span>
              </div>
              {discountTotal > 0 && (
                <div className="flex justify-between text-slate-600">
                  <span>Discount</span><span>− {fmt(discountTotal)}</span>
                </div>
              )}
              <div className="flex justify-between text-slate-600">
                <span>Taxable Value</span><span>{fmt(taxableTotal)}</span>
              </div>
              <div className="flex justify-between text-slate-600">
                <span>GST</span><span>{fmt(gstTotal)}</span>
              </div>
              {Math.abs(roundOff) > 0.001 && (
                <div className="flex justify-between text-slate-600">
                  <span>Round Off</span><span>{roundOff > 0 ? '+' : ''}{fmt(roundOff)}</span>
                </div>
              )}
              <div className="flex justify-between font-bold text-base text-slate-800 border-t border-slate-100 pt-2 mt-2">
                <span>Total</span><span>{fmt(total)}</span>
              </div>
              {invoice && invoice.paid_amount > 0 && (
                <div className="flex justify-between text-green-600 text-sm">
                  <span>Paid</span><span>{fmt(invoice.paid_amount)}</span>
                </div>
              )}
            </div>

            {/* Action buttons */}
            <div className="mt-5 space-y-2">
              {(!invoice || invoice.status === 'draft') && (
                <>
                  <button
                    onClick={() => save(false)}
                    disabled={saving}
                    className="w-full py-2 text-sm font-medium border border-slate-200 text-slate-700 rounded-lg hover:bg-slate-50 disabled:opacity-50"
                  >
                    {saving ? 'Saving…' : 'Save Draft'}
                  </button>
                  <button
                    onClick={() => save(true)}
                    disabled={saving}
                    className="w-full py-2 text-sm font-medium bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg disabled:opacity-50"
                  >
                    {saving ? 'Saving…' : 'Confirm Invoice'}
                  </button>
                </>
              )}
              {invoice?.status === 'confirmed' && (
                <>
                  <button
                    onClick={() => changeStatus('paid')}
                    disabled={saving}
                    className="w-full py-2 text-sm font-medium bg-green-600 hover:bg-green-700 text-white rounded-lg disabled:opacity-50"
                  >
                    Mark as Paid
                  </button>
                  <button
                    onClick={() => changeStatus('cancelled')}
                    disabled={saving}
                    className="w-full py-2 text-sm font-medium border border-red-200 text-red-600 rounded-lg hover:bg-red-50 disabled:opacity-50"
                  >
                    Cancel Invoice
                  </button>
                </>
              )}
              {(invoice?.status === 'paid' || invoice?.status === 'cancelled') && (
                <div className="text-center text-sm text-slate-400">
                  This invoice is {invoice.status}.
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
