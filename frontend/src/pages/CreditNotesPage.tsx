import { useState, useEffect, useCallback } from 'react'
import { api } from '../lib/api'
import { CreditNote } from '../types'
import { getUser, canDelete } from '../lib/auth'
import { ConfirmDialog } from '../components/ConfirmDialog'

function fmt(n: number) {
  return '₹' + n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

export function CreditNotesPage() {
  const user = getUser()
  const [notes, setNotes] = useState<CreditNote[]>([])
  const [loading, setLoading] = useState(false)
  const [showForm, setShowForm] = useState(false)
  const [deleteId, setDeleteId] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await api.get<CreditNote[]>('/credit-notes?limit=100')
      setNotes(Array.isArray(data) ? data : [])
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  async function handleDelete() {
    if (!deleteId) return
    await api.delete(`/credit-notes/${deleteId}`)
    setDeleteId(null)
    load()
  }

  const canWrite = ['owner', 'accountant'].includes(user?.role ?? '')

  return (
    <div className="p-6">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-xl font-bold text-slate-800">Credit Notes</h1>
          <p className="text-sm text-slate-500 mt-0.5">Sales returns and credit adjustments to customers</p>
        </div>
        {canWrite && (
          <button onClick={() => setShowForm(true)}
            className="bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700">
            + New Credit Note
          </button>
        )}
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-slate-100 overflow-hidden">
        {loading ? (
          <div className="p-12 text-center text-slate-400">Loading…</div>
        ) : notes.length === 0 ? (
          <div className="p-12 text-center text-slate-400">No credit notes yet.</div>
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-slate-50 border-b border-slate-100">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Note #</th>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Date</th>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Client</th>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Against Invoice</th>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Reason</th>
                <th className="text-right px-4 py-3 font-medium text-slate-600">Amount</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {notes.map(n => (
                <tr key={n.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-medium text-indigo-700">{n.note_number || '—'}</td>
                  <td className="px-4 py-3">{n.note_date}</td>
                  <td className="px-4 py-3">{n.client_name || '—'}</td>
                  <td className="px-4 py-3 text-slate-500 text-xs">{n.original_invoice_number || '—'}</td>
                  <td className="px-4 py-3 text-slate-600 max-w-xs truncate">{n.reason || '—'}</td>
                  <td className="px-4 py-3 text-right font-bold text-green-700">{fmt(n.total_amount)}</td>
                  <td className="px-4 py-3 text-right">
                    {canDelete(user?.role ?? '') && (
                      <button onClick={() => setDeleteId(n.id)}
                        className="text-red-500 hover:text-red-700 text-xs px-2 py-1 rounded">
                        Delete
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {showForm && (
        <CreditNoteFormModal onClose={() => setShowForm(false)} onSaved={() => { setShowForm(false); load() }} />
      )}
      <ConfirmDialog
        open={!!deleteId}
        title="Delete Credit Note?"
        message="This credit note will be permanently removed."
        onConfirm={handleDelete}
        onCancel={() => setDeleteId(null)}
      />
    </div>
  )
}

function CreditNoteFormModal({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10))
  const [clientSearch, setClientSearch] = useState('')
  const [clientId, setClientId] = useState('')
  const [clientResults, setClientResults] = useState<{ id: string; name: string }[]>([])
  const [reason, setReason] = useState('')
  const [amount, setAmount] = useState('')
  const [gstRate, setGstRate] = useState('18')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function searchClients(val: string) {
    setClientSearch(val); setClientId('')
    if (!val) { setClientResults([]); return }
    const data = await api.get<{ id: string; name: string }[]>(
      `/clients?q=${encodeURIComponent(val)}&limit=8`
    )
    setClientResults(Array.isArray(data) ? data : [])
  }

  async function handleSave() {
    if (!amount || !clientId) return
    setSaving(true); setError('')
    try {
      const taxableValue = parseFloat(amount)
      const rate = parseFloat(gstRate)
      const halfGst = (taxableValue * rate) / 200
      await api.post('/credit-notes', {
        note_date: date,
        client_id: clientId,
        reason: reason || null,
        taxable_value: taxableValue,
        gst_rate: rate,
        cgst_amount: halfGst,
        sgst_amount: halfGst,
        igst_amount: 0,
        total_amount: taxableValue + halfGst * 2,
      })
      onSaved()
    } catch (e: unknown) {
      setError((e as { detail?: string })?.detail ?? 'Failed to save.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-md p-6">
        <div className="flex items-center justify-between mb-5">
          <h2 className="font-bold text-slate-800">New Credit Note</h2>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-600 text-xl leading-none">×</button>
        </div>
        <div className="space-y-3">
          <div>
            <label className="text-xs text-slate-500 mb-1 block">Date</label>
            <input type="date" value={date} onChange={e => setDate(e.target.value)}
              className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full" />
          </div>
          <div className="relative">
            <label className="text-xs text-slate-500 mb-1 block">Client</label>
            <input type="text" value={clientSearch} onChange={e => searchClients(e.target.value)}
              placeholder="Search client…"
              className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full" />
            {clientResults.length > 0 && (
              <div className="absolute z-10 mt-1 bg-white border border-slate-200 rounded-lg shadow-lg w-full max-h-40 overflow-y-auto">
                {clientResults.map(c => (
                  <button key={c.id} className="w-full text-left px-3 py-2 text-sm hover:bg-slate-50"
                    onClick={() => { setClientId(c.id); setClientSearch(c.name); setClientResults([]) }}>
                    {c.name}
                  </button>
                ))}
              </div>
            )}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs text-slate-500 mb-1 block">Taxable Value (₹)</label>
              <input type="number" min="0" step="0.01" value={amount} onChange={e => setAmount(e.target.value)}
                placeholder="0.00"
                className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full" />
            </div>
            <div>
              <label className="text-xs text-slate-500 mb-1 block">GST Rate (%)</label>
              <select value={gstRate} onChange={e => setGstRate(e.target.value)}
                className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full">
                {['0', '5', '12', '18', '28'].map(r => <option key={r} value={r}>{r}%</option>)}
              </select>
            </div>
          </div>
          <div>
            <label className="text-xs text-slate-500 mb-1 block">Reason</label>
            <input type="text" value={reason} onChange={e => setReason(e.target.value)}
              placeholder="e.g. Goods returned, pricing error"
              className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full" />
          </div>
          {amount && (
            <div className="bg-slate-50 rounded-lg p-3 text-xs text-slate-600 space-y-1">
              <div className="flex justify-between">
                <span>Taxable Value</span>
                <span>₹{parseFloat(amount || '0').toLocaleString('en-IN', { minimumFractionDigits: 2 })}</span>
              </div>
              <div className="flex justify-between">
                <span>GST ({gstRate}%)</span>
                <span>₹{(parseFloat(amount || '0') * parseFloat(gstRate) / 100).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</span>
              </div>
              <div className="flex justify-between font-semibold text-slate-800 border-t border-slate-200 pt-1">
                <span>Total Credit</span>
                <span>₹{(parseFloat(amount || '0') * (1 + parseFloat(gstRate) / 100)).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</span>
              </div>
            </div>
          )}
          {error && <p className="text-red-500 text-sm">{error}</p>}
          <div className="flex gap-3 pt-2">
            <button onClick={onClose}
              className="flex-1 border border-slate-300 text-slate-700 py-2 rounded-lg text-sm">Cancel</button>
            <button onClick={handleSave} disabled={saving || !amount || !clientId}
              className="flex-1 bg-indigo-600 text-white py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50">
              {saving ? 'Saving…' : 'Create Note'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
