import { useState, useEffect, useCallback, useRef } from 'react'
import { api } from '../lib/api'
import { PaymentReceipt, Client, Invoice } from '../types'
import { getUser, canDelete } from '../lib/auth'
import { ConfirmDialog } from '../components/ConfirmDialog'

function fmt(n: number) {
  return '₹' + n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

const MODES = ['cash', 'upi', 'card', 'bank_transfer', 'cheque'] as const
const MODE_BADGE: Record<string, string> = {
  cash: 'bg-green-100 text-green-700',
  upi: 'bg-purple-100 text-purple-700',
  card: 'bg-blue-100 text-blue-700',
  bank_transfer: 'bg-amber-100 text-amber-700',
  cheque: 'bg-slate-100 text-slate-600',
}

export function PaymentsPage() {
  const user = getUser()
  const [receipts, setReceipts] = useState<PaymentReceipt[]>([])
  const [loading, setLoading]   = useState(false)
  const [showForm, setShowForm] = useState(false)
  const [deleteId, setDeleteId] = useState<string | null>(null)
  const [stats, setStats]       = useState<{ today_received: number; month_received: number } | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [data, s] = await Promise.all([
        api.get<PaymentReceipt[]>('/payments?limit=100'),
        api.get<{ today_received: number; month_received: number }>('/payments/stats'),
      ])
      setReceipts(Array.isArray(data) ? data : [])
      setStats(s)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  async function handleDelete() {
    if (!deleteId) return
    await api.delete(`/payments/${deleteId}`)
    setDeleteId(null)
    load()
  }

  return (
    <div className="p-6">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold text-slate-800">Payments Received</h1>
        <button onClick={() => setShowForm(true)}
          className="bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700">
          + Record Payment
        </button>
      </div>

      {/* Stats */}
      {stats && (
        <div className="grid grid-cols-2 gap-4 mb-6">
          <div className="bg-white rounded-xl border border-slate-100 p-4 shadow-sm">
            <div className="text-xs text-slate-500 mb-1">Today's Collections</div>
            <div className="text-2xl font-bold text-slate-800">{fmt(stats.today_received)}</div>
          </div>
          <div className="bg-white rounded-xl border border-slate-100 p-4 shadow-sm">
            <div className="text-xs text-slate-500 mb-1">This Month</div>
            <div className="text-2xl font-bold text-slate-800">{fmt(stats.month_received)}</div>
          </div>
        </div>
      )}

      {/* Table */}
      <div className="bg-white rounded-xl shadow-sm border border-slate-100 overflow-hidden">
        {loading ? (
          <div className="p-12 text-center text-slate-400">Loading…</div>
        ) : receipts.length === 0 ? (
          <div className="p-12 text-center text-slate-400">No payments recorded yet.</div>
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-slate-50 border-b border-slate-100">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Date</th>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Client</th>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Mode</th>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Reference</th>
                <th className="text-right px-4 py-3 font-medium text-slate-600">Amount</th>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Invoices</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {receipts.map(r => (
                <tr key={r.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3">{r.receipt_date}</td>
                  <td className="px-4 py-3">{r.client_name || <span className="text-slate-400">Walk-in</span>}</td>
                  <td className="px-4 py-3">
                    <span className={`inline-block px-2 py-0.5 rounded-full text-xs font-medium capitalize ${MODE_BADGE[r.payment_mode] || 'bg-slate-100 text-slate-600'}`}>
                      {r.payment_mode.replace('_', ' ')}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-slate-500 text-xs">{r.reference || '—'}</td>
                  <td className="px-4 py-3 text-right font-bold text-green-700">{fmt(r.amount)}</td>
                  <td className="px-4 py-3 text-xs text-slate-500">
                    {r.allocations.length === 0
                      ? '—'
                      : r.allocations.map(a => a.invoice_number || a.invoice_id.slice(0, 6)).join(', ')}
                  </td>
                  <td className="px-4 py-3 text-right">
                    {canDelete(user?.role ?? '') && (
                      <button onClick={() => setDeleteId(r.id)}
                        className="text-red-500 hover:text-red-700 text-xs px-2 py-1 rounded">Delete</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {showForm && (
        <PaymentForm onClose={() => setShowForm(false)} onSaved={() => { setShowForm(false); load() }} />
      )}

      <ConfirmDialog
        open={!!deleteId}
        title="Delete Payment?"
        message="This will reverse the payment allocation and may revert invoice status."
        onConfirm={handleDelete}
        onCancel={() => setDeleteId(null)}
      />
    </div>
  )
}

function PaymentForm({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const [clientSearch, setClientSearch] = useState('')
  const [clientId, setClientId]         = useState<string | null>(null)
  const [clientResults, setClientResults] = useState<Client[]>([])
  const [date, setDate]         = useState(new Date().toISOString().slice(0, 10))
  const [amount, setAmount]     = useState('')
  const [mode, setMode]         = useState<string>('cash')
  const [ref, setRef]           = useState('')
  const [notes, setNotes]       = useState('')
  const [invoices, setInvoices] = useState<Invoice[]>([])
  const [allocations, setAllocations] = useState<Record<string, number>>({})
  const [saving, setSaving]     = useState(false)
  const [error, setError]       = useState('')
  const clientTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  async function searchClients(q: string) {
    setClientSearch(q); setClientId(null)
    if (clientTimer.current) clearTimeout(clientTimer.current)
    if (!q) { setClientResults([]); return }
    clientTimer.current = setTimeout(async () => {
      const data = await api.get<Client[]>(`/clients?q=${encodeURIComponent(q)}&limit=8`)
      setClientResults(Array.isArray(data) ? data : [])
    }, 300)
  }

  async function selectClient(c: Client) {
    setClientId(c.id); setClientSearch(c.name); setClientResults([])
    const data = await api.get<Invoice[]>(`/invoices?status=confirmed&limit=50`)
    const pending = (Array.isArray(data) ? data : []).filter(
      (inv: Invoice) => inv.client_id === c.id && inv.paid_amount < inv.total_amount
    )
    setInvoices(pending)
  }

  function setAlloc(inv_id: string, val: string) {
    setAllocations(prev => ({ ...prev, [inv_id]: parseFloat(val) || 0 }))
  }

  async function handleSave() {
    setSaving(true); setError('')
    try {
      await api.post('/payments', {
        client_id: clientId,
        receipt_date: date,
        amount: parseFloat(amount) || 0,
        payment_mode: mode,
        reference: ref || null,
        notes: notes || null,
        allocations: Object.entries(allocations)
          .filter(([, v]) => v > 0)
          .map(([invoice_id, allocated_amount]) => ({ invoice_id, allocated_amount })),
      })
      onSaved()
    } catch (e: unknown) {
      const err = e as { detail?: string }
      setError(err?.detail || 'Failed to save payment.')
    } finally {
      setSaving(false)
    }
  }

  const allocTotal = Object.values(allocations).reduce((s, v) => s + v, 0)
  const amtNum = parseFloat(amount) || 0

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-lg p-6">
        <div className="flex items-center justify-between mb-5">
          <h2 className="font-bold text-slate-800">Record Payment</h2>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-600 text-xl">×</button>
        </div>

        <div className="space-y-3">
          <div className="relative">
            <label className="text-xs text-slate-500 mb-1 block">Client (optional)</label>
            <input type="text" value={clientSearch} onChange={e => searchClients(e.target.value)}
              placeholder="Search client…"
              className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full" />
            {clientResults.length > 0 && (
              <div className="absolute z-10 mt-1 bg-white border border-slate-200 rounded-lg shadow-lg w-full max-h-40 overflow-y-auto">
                {clientResults.map(c => (
                  <button key={c.id} className="w-full text-left px-3 py-2 text-sm hover:bg-slate-50"
                    onClick={() => selectClient(c)}>{c.name}</button>
                ))}
              </div>
            )}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs text-slate-500 mb-1 block">Date</label>
              <input type="date" value={date} onChange={e => setDate(e.target.value)}
                className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full" />
            </div>
            <div>
              <label className="text-xs text-slate-500 mb-1 block">Amount (₹)</label>
              <input type="number" min="0" step="0.01" value={amount} onChange={e => setAmount(e.target.value)}
                placeholder="0.00"
                className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full" />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs text-slate-500 mb-1 block">Mode</label>
              <select value={mode} onChange={e => setMode(e.target.value)}
                className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full">
                {MODES.map(m => <option key={m} value={m}>{m.replace('_', ' ')}</option>)}
              </select>
            </div>
            <div>
              <label className="text-xs text-slate-500 mb-1 block">Reference / UTR</label>
              <input type="text" value={ref} onChange={e => setRef(e.target.value)}
                placeholder="Optional"
                className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full" />
            </div>
          </div>

          {invoices.length > 0 && (
            <div>
              <label className="text-xs text-slate-500 mb-1 block">Allocate to Invoices</label>
              <div className="border border-slate-200 rounded-lg divide-y divide-slate-100 max-h-36 overflow-y-auto">
                {invoices.map(inv => (
                  <div key={inv.id} className="flex items-center gap-2 px-3 py-2 text-sm">
                    <span className="flex-1 text-slate-700">{inv.invoice_number}</span>
                    <span className="text-slate-400 text-xs">Due: {fmt(inv.total_amount - inv.paid_amount)}</span>
                    <input type="number" min="0" step="0.01"
                      value={allocations[inv.id] || ''}
                      onChange={e => setAlloc(inv.id, e.target.value)}
                      className="border border-slate-200 rounded px-2 py-1 w-24 text-right text-xs" />
                  </div>
                ))}
              </div>
              {allocTotal > amtNum + 0.01 && (
                <p className="text-red-500 text-xs mt-1">Allocations (₹{allocTotal.toFixed(2)}) exceed payment amount.</p>
              )}
            </div>
          )}

          {error && <p className="text-red-500 text-sm">{error}</p>}

          <div className="flex gap-3 pt-2">
            <button onClick={onClose} className="flex-1 border border-slate-300 text-slate-700 py-2 rounded-lg text-sm">Cancel</button>
            <button onClick={handleSave} disabled={saving || !amtNum}
              className="flex-1 bg-indigo-600 text-white py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50">
              {saving ? 'Saving…' : 'Save Payment'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
