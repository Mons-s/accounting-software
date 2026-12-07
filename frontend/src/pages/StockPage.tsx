import { useState, useEffect, useCallback } from 'react'
import { api } from '../lib/api'
import { StockItem, Warehouse } from '../types'
import { getUser } from '../lib/auth'

function fmt(n: number, unit: string) {
  return `${n.toLocaleString('en-IN', { maximumFractionDigits: 2 })} ${unit}`
}

const qtyBadge = (qty: number) =>
  qty <= 0
    ? 'bg-red-100 text-red-700'
    : qty <= 5
    ? 'bg-amber-100 text-amber-700'
    : 'bg-green-100 text-green-700'

export function StockPage() {
  const user = getUser()
  const [items, setItems] = useState<StockItem[]>([])
  const [warehouses, setWarehouses] = useState<Warehouse[]>([])
  const [warehouseId, setWarehouseId] = useState('')
  const [q, setQ] = useState('')
  const [loading, setLoading] = useState(false)
  const [summary, setSummary] = useState<{ total_items: number; low_stock: number; out_of_stock: number } | null>(null)
  const [showAdj, setShowAdj] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = new URLSearchParams({ limit: '200' })
      if (warehouseId) params.set('warehouse_id', warehouseId)
      if (q) params.set('q', q)
      const [data, sumData] = await Promise.all([
        api.get<StockItem[]>(`/stock?${params}`),
        api.get<{ total_items: number; low_stock: number; out_of_stock: number }>('/stock/summary'),
      ])
      setItems(Array.isArray(data) ? data : [])
      setSummary(sumData)
    } finally {
      setLoading(false)
    }
  }, [warehouseId, q])

  useEffect(() => {
    api.get<Warehouse[]>('/stock/warehouses').then(d => {
      setWarehouses(Array.isArray(d) ? d : [])
    })
  }, [])

  useEffect(() => { load() }, [load])

  const canWrite = ['owner', 'accountant', 'stock_manager', 'branch_manager'].includes(user?.role ?? '')

  return (
    <div className="p-6">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold text-slate-800">Stock / Godowns</h1>
        {canWrite && (
          <button onClick={() => setShowAdj(true)}
            className="bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700">
            + Stock Adjustment
          </button>
        )}
      </div>

      {summary && (
        <div className="grid grid-cols-3 gap-4 mb-6">
          {[
            { label: 'Total SKUs', value: summary.total_items, cls: '' },
            { label: 'Low Stock (≤5)', value: summary.low_stock, cls: 'text-amber-700' },
            { label: 'Out of Stock', value: summary.out_of_stock, cls: 'text-red-700' },
          ].map(c => (
            <div key={c.label} className="bg-white rounded-xl border border-slate-100 p-4 shadow-sm">
              <div className="text-xs text-slate-500 mb-1">{c.label}</div>
              <div className={`text-2xl font-bold ${c.cls || 'text-slate-800'}`}>{c.value}</div>
            </div>
          ))}
        </div>
      )}

      <div className="flex gap-3 mb-4">
        <input type="text" placeholder="Search product…" value={q} onChange={e => setQ(e.target.value)}
          className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-60 focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500" />
        {warehouses.length > 1 && (
          <select value={warehouseId} onChange={e => setWarehouseId(e.target.value)}
            className="border border-slate-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500">
            <option value="">All Warehouses</option>
            {warehouses.map(w => <option key={w.id} value={w.id}>{w.name}</option>)}
          </select>
        )}
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-slate-100 overflow-hidden">
        {loading ? (
          <div className="p-12 text-center text-slate-400">Loading…</div>
        ) : items.length === 0 ? (
          <div className="p-12 text-center text-slate-400">
            No stock records yet. Add products and record purchases to see inventory here.
          </div>
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-slate-50 border-b border-slate-100">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Product</th>
                <th className="text-left px-4 py-3 font-medium text-slate-600">SKU</th>
                {warehouses.length > 1 && <th className="text-left px-4 py-3 font-medium text-slate-600">Warehouse</th>}
                <th className="text-right px-4 py-3 font-medium text-slate-600">Quantity</th>
                <th className="text-center px-4 py-3 font-medium text-slate-600">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {items.map(item => (
                <tr key={item.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-medium text-slate-800">{item.product_name}</td>
                  <td className="px-4 py-3 text-slate-500 text-xs">{item.sku || '—'}</td>
                  {warehouses.length > 1 && (
                    <td className="px-4 py-3 text-slate-600">
                      {warehouses.find(w => w.id === item.warehouse_id)?.name ?? '—'}
                    </td>
                  )}
                  <td className="px-4 py-3 text-right font-medium">{fmt(item.quantity, item.unit)}</td>
                  <td className="px-4 py-3 text-center">
                    <span className={`inline-block px-2 py-0.5 rounded-full text-xs font-medium ${qtyBadge(item.quantity)}`}>
                      {item.quantity <= 0 ? 'Out' : item.quantity <= 5 ? 'Low' : 'OK'}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {showAdj && (
        <AdjustmentModal
          warehouses={warehouses}
          onClose={() => setShowAdj(false)}
          onSaved={() => { setShowAdj(false); load() }}
        />
      )}
    </div>
  )
}

function AdjustmentModal({ warehouses, onClose, onSaved }: {
  warehouses: Warehouse[]
  onClose: () => void
  onSaved: () => void
}) {
  const [warehouseId, setWarehouseId] = useState(warehouses[0]?.id ?? '')
  const [productSearch, setProductSearch] = useState('')
  const [productId, setProductId] = useState('')
  const [productResults, setProductResults] = useState<{ id: string; name: string; sku: string | null }[]>([])
  const [change, setChange] = useState('')
  const [reason, setReason] = useState('adjustment')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function searchProducts(val: string) {
    setProductSearch(val)
    setProductId('')
    if (!val) { setProductResults([]); return }
    const data = await api.get<{ id: string; name: string; sku: string | null }[]>(
      `/products?q=${encodeURIComponent(val)}&limit=8`
    )
    setProductResults(Array.isArray(data) ? data : [])
  }

  async function handleSave() {
    if (!productId || !warehouseId || !change) return
    setSaving(true); setError('')
    try {
      await api.post('/stock/adjustment', {
        warehouse_id: warehouseId,
        product_id: productId,
        quantity_change: parseFloat(change),
        reason,
      })
      onSaved()
    } catch (e: unknown) {
      setError((e as { detail?: string })?.detail ?? 'Failed to save adjustment.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-md p-6">
        <div className="flex items-center justify-between mb-5">
          <h2 className="font-bold text-slate-800">Stock Adjustment</h2>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-600 text-xl leading-none">×</button>
        </div>
        <div className="space-y-3">
          {warehouses.length > 1 && (
            <div>
              <label className="text-xs text-slate-500 mb-1 block">Warehouse</label>
              <select value={warehouseId} onChange={e => setWarehouseId(e.target.value)}
                className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full">
                {warehouses.map(w => <option key={w.id} value={w.id}>{w.name}</option>)}
              </select>
            </div>
          )}
          <div className="relative">
            <label className="text-xs text-slate-500 mb-1 block">Product</label>
            <input type="text" value={productSearch} onChange={e => searchProducts(e.target.value)}
              placeholder="Search product…"
              className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full" />
            {productResults.length > 0 && (
              <div className="absolute z-10 mt-1 bg-white border border-slate-200 rounded-lg shadow-lg w-full max-h-40 overflow-y-auto">
                {productResults.map(p => (
                  <button key={p.id} className="w-full text-left px-3 py-2 text-sm hover:bg-slate-50"
                    onClick={() => { setProductId(p.id); setProductSearch(p.name); setProductResults([]) }}>
                    {p.name}{p.sku ? ` (${p.sku})` : ''}
                  </button>
                ))}
              </div>
            )}
          </div>
          <div>
            <label className="text-xs text-slate-500 mb-1 block">Quantity Change (+ in / − out)</label>
            <input type="number" step="0.01" value={change} onChange={e => setChange(e.target.value)}
              placeholder="e.g. 10 or -5"
              className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full" />
          </div>
          <div>
            <label className="text-xs text-slate-500 mb-1 block">Reason</label>
            <select value={reason} onChange={e => setReason(e.target.value)}
              className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full">
              {['adjustment', 'opening_balance', 'damage', 'theft', 'returned_to_vendor', 'other'].map(r =>
                <option key={r} value={r}>{r.replace(/_/g, ' ')}</option>
              )}
            </select>
          </div>
          {error && <p className="text-red-500 text-sm">{error}</p>}
          <div className="flex gap-3 pt-2">
            <button onClick={onClose}
              className="flex-1 border border-slate-300 text-slate-700 py-2 rounded-lg text-sm">Cancel</button>
            <button onClick={handleSave} disabled={saving || !productId || !change}
              className="flex-1 bg-indigo-600 text-white py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50">
              {saving ? 'Saving…' : 'Save'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
