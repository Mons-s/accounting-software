import { useState, useEffect, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { Purchase } from '../types'
import { getUser, canDelete } from '../lib/auth'
import { ConfirmDialog } from '../components/ConfirmDialog'

const STATUS_TABS = ['all', 'draft', 'confirmed', 'paid', 'cancelled'] as const

const STATUS_BADGE: Record<string, string> = {
  draft:     'bg-slate-100 text-slate-600',
  confirmed: 'bg-blue-100 text-blue-700',
  paid:      'bg-green-100 text-green-700',
  cancelled: 'bg-red-100 text-red-600',
}

function fmt(n: number) {
  return '₹' + n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

export function PurchasesPage() {
  const navigate  = useNavigate()
  const user      = getUser()
  const [purchases, setPurchases] = useState<Purchase[]>([])
  const [tab, setTab]   = useState<typeof STATUS_TABS[number]>('all')
  const [q, setQ]       = useState('')
  const [loading, setLoading] = useState(false)
  const [deleteId, setDeleteId] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = new URLSearchParams({ limit: '100' })
      if (tab !== 'all') params.set('status', tab)
      if (q) params.set('q', q)
      const data = await api.get<Purchase[]>(`/purchases?${params}`)
      setPurchases(Array.isArray(data) ? data : [])
    } finally {
      setLoading(false)
    }
  }, [tab, q])

  useEffect(() => { load() }, [load])

  async function handleDelete() {
    if (!deleteId) return
    await api.delete(`/purchases/${deleteId}`)
    setDeleteId(null)
    load()
  }

  return (
    <div className="p-6">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold text-slate-800">Purchases</h1>
        <button
          onClick={() => navigate('/purchases/new')}
          className="bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700"
        >
          + New Bill
        </button>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 mb-4 border-b border-slate-200">
        {STATUS_TABS.map(t => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-4 py-2 text-sm font-medium capitalize border-b-2 -mb-px transition-colors ${
              tab === t
                ? 'border-indigo-600 text-indigo-600'
                : 'border-transparent text-slate-500 hover:text-slate-700'
            }`}
          >{t}</button>
        ))}
      </div>

      {/* Search */}
      <div className="mb-4">
        <input
          type="text" placeholder="Search bill number…" value={q}
          onChange={e => setQ(e.target.value)}
          className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-72 focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
        />
      </div>

      {/* Table */}
      <div className="bg-white rounded-xl shadow-sm border border-slate-100 overflow-hidden">
        {loading ? (
          <div className="p-12 text-center text-slate-400">Loading…</div>
        ) : purchases.length === 0 ? (
          <div className="p-12 text-center text-slate-400">No purchases found.</div>
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-slate-50 border-b border-slate-100">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Bill #</th>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Date</th>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Vendor</th>
                <th className="text-right px-4 py-3 font-medium text-slate-600">Amount</th>
                <th className="text-center px-4 py-3 font-medium text-slate-600">Status</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {purchases.map(p => (
                <tr
                  key={p.id}
                  className="hover:bg-slate-50 cursor-pointer"
                  onClick={() => navigate(`/purchases/${p.id}`)}
                >
                  <td className="px-4 py-3 font-medium text-slate-800">
                    {p.bill_number || <span className="text-slate-400 italic">Draft</span>}
                  </td>
                  <td className="px-4 py-3 text-slate-600">{p.bill_date}</td>
                  <td className="px-4 py-3 text-slate-600">{p.vendor_name || '—'}</td>
                  <td className="px-4 py-3 text-right font-medium">{fmt(p.total_amount)}</td>
                  <td className="px-4 py-3 text-center">
                    <span className={`inline-block px-2 py-0.5 rounded-full text-xs font-medium capitalize ${STATUS_BADGE[p.status] || ''}`}>
                      {p.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right" onClick={e => e.stopPropagation()}>
                    {p.status === 'draft' && canDelete(user?.role ?? '') && (
                      <button
                        onClick={() => setDeleteId(p.id)}
                        className="text-red-500 hover:text-red-700 text-xs px-2 py-1 rounded"
                      >Delete</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <ConfirmDialog
        open={!!deleteId}
        title="Delete Purchase?"
        message="This draft will be permanently deleted."
        onConfirm={handleDelete}
        onCancel={() => setDeleteId(null)}
      />
    </div>
  )
}
