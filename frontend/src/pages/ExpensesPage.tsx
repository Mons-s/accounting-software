import { useState, useEffect, useCallback } from 'react'
import { api } from '../lib/api'
import { Expense } from '../types'
import { getUser, canDelete } from '../lib/auth'
import { ConfirmDialog } from '../components/ConfirmDialog'

const CATEGORIES = ['rent', 'utilities', 'supplies', 'travel', 'staff', 'maintenance', 'marketing', 'bank_charges', 'other']
const MODES = ['cash', 'upi', 'card', 'bank_transfer', 'cheque']

const CAT_COLOR: Record<string, string> = {
  rent: 'bg-purple-100 text-purple-700',
  utilities: 'bg-blue-100 text-blue-700',
  supplies: 'bg-cyan-100 text-cyan-700',
  travel: 'bg-orange-100 text-orange-700',
  staff: 'bg-green-100 text-green-700',
  maintenance: 'bg-amber-100 text-amber-700',
  marketing: 'bg-pink-100 text-pink-700',
  bank_charges: 'bg-slate-100 text-slate-600',
  other: 'bg-slate-100 text-slate-600',
}

function fmt(n: number) {
  return '₹' + n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

export function ExpensesPage() {
  const user = getUser()
  const [expenses, setExpenses] = useState<Expense[]>([])
  const [cat, setCat] = useState('')
  const [loading, setLoading] = useState(false)
  const [showForm, setShowForm] = useState(false)
  const [deleteId, setDeleteId] = useState<string | null>(null)
  const [stats, setStats] = useState<{ today_expenses: number; month_expenses: number } | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = new URLSearchParams({ limit: '100' })
      if (cat) params.set('category', cat)
      const [data, s] = await Promise.all([
        api.get<Expense[]>(`/expenses?${params}`),
        api.get<{ today_expenses: number; month_expenses: number }>('/expenses/stats'),
      ])
      setExpenses(Array.isArray(data) ? data : [])
      setStats(s)
    } finally {
      setLoading(false)
    }
  }, [cat])

  useEffect(() => { load() }, [load])

  async function handleDelete() {
    if (!deleteId) return
    await api.delete(`/expenses/${deleteId}`)
    setDeleteId(null)
    load()
  }

  const canWrite = ['owner', 'accountant', 'stock_manager', 'branch_manager'].includes(user?.role ?? '')

  return (
    <div className="p-6">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold text-slate-800">Expenses</h1>
        {canWrite && (
          <button onClick={() => setShowForm(true)}
            className="bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700">
            + Add Expense
          </button>
        )}
      </div>

      {stats && (
        <div className="grid grid-cols-2 gap-4 mb-6">
          <div className="bg-white rounded-xl border border-slate-100 p-4 shadow-sm">
            <div className="text-xs text-slate-500 mb-1">Today's Expenses</div>
            <div className="text-2xl font-bold text-red-700">{fmt(stats.today_expenses)}</div>
          </div>
          <div className="bg-white rounded-xl border border-slate-100 p-4 shadow-sm">
            <div className="text-xs text-slate-500 mb-1">This Month</div>
            <div className="text-2xl font-bold text-slate-800">{fmt(stats.month_expenses)}</div>
          </div>
        </div>
      )}

      <div className="flex flex-wrap gap-1 mb-4">
        {['', ...CATEGORIES].map(c => (
          <button key={c} onClick={() => setCat(c)}
            className={`px-3 py-1 rounded-full text-xs font-medium border transition-colors ${
              cat === c
                ? 'bg-indigo-600 text-white border-indigo-600'
                : 'text-slate-500 border-slate-200 hover:border-indigo-300'
            }`}>
            {c || 'All'}
          </button>
        ))}
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-slate-100 overflow-hidden">
        {loading ? (
          <div className="p-12 text-center text-slate-400">Loading…</div>
        ) : expenses.length === 0 ? (
          <div className="p-12 text-center text-slate-400">No expenses recorded yet.</div>
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-slate-50 border-b border-slate-100">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Date</th>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Category</th>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Description</th>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Mode</th>
                <th className="text-right px-4 py-3 font-medium text-slate-600">Amount</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {expenses.map(e => (
                <tr key={e.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3">{e.expense_date}</td>
                  <td className="px-4 py-3">
                    <span className={`inline-block px-2 py-0.5 rounded-full text-xs font-medium capitalize ${CAT_COLOR[e.category] ?? CAT_COLOR.other}`}>
                      {e.category.replace(/_/g, ' ')}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-slate-600">
                    {e.description || (e.vendor_name ? `Vendor: ${e.vendor_name}` : '—')}
                  </td>
                  <td className="px-4 py-3 text-slate-500 text-xs capitalize">{e.payment_mode.replace(/_/g, ' ')}</td>
                  <td className="px-4 py-3 text-right font-bold text-red-700">{fmt(e.amount)}</td>
                  <td className="px-4 py-3 text-right">
                    {canDelete(user?.role ?? '') && (
                      <button onClick={() => setDeleteId(e.id)}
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
        <ExpenseFormModal onClose={() => setShowForm(false)} onSaved={() => { setShowForm(false); load() }} />
      )}
      <ConfirmDialog
        open={!!deleteId}
        title="Delete Expense?"
        message="This expense will be permanently removed."
        onConfirm={handleDelete}
        onCancel={() => setDeleteId(null)}
      />
    </div>
  )
}

function ExpenseFormModal({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10))
  const [category, setCategory] = useState('other')
  const [description, setDescription] = useState('')
  const [amount, setAmount] = useState('')
  const [mode, setMode] = useState('cash')
  const [reference, setReference] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function handleSave() {
    if (!amount) return
    setSaving(true); setError('')
    try {
      await api.post('/expenses', {
        expense_date: date,
        category,
        description: description || null,
        amount: parseFloat(amount),
        payment_mode: mode,
        reference: reference || null,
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
          <h2 className="font-bold text-slate-800">Add Expense</h2>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-600 text-xl leading-none">×</button>
        </div>
        <div className="space-y-3">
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
              <label className="text-xs text-slate-500 mb-1 block">Category</label>
              <select value={category} onChange={e => setCategory(e.target.value)}
                className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full">
                {CATEGORIES.map(c => <option key={c} value={c}>{c.replace(/_/g, ' ')}</option>)}
              </select>
            </div>
            <div>
              <label className="text-xs text-slate-500 mb-1 block">Payment Mode</label>
              <select value={mode} onChange={e => setMode(e.target.value)}
                className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full">
                {MODES.map(m => <option key={m} value={m}>{m.replace(/_/g, ' ')}</option>)}
              </select>
            </div>
          </div>
          <div>
            <label className="text-xs text-slate-500 mb-1 block">Description</label>
            <input type="text" value={description} onChange={e => setDescription(e.target.value)}
              placeholder="Optional"
              className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full" />
          </div>
          <div>
            <label className="text-xs text-slate-500 mb-1 block">Reference / Receipt #</label>
            <input type="text" value={reference} onChange={e => setReference(e.target.value)}
              placeholder="Optional"
              className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full" />
          </div>
          {error && <p className="text-red-500 text-sm">{error}</p>}
          <div className="flex gap-3 pt-2">
            <button onClick={onClose}
              className="flex-1 border border-slate-300 text-slate-700 py-2 rounded-lg text-sm">Cancel</button>
            <button onClick={handleSave} disabled={saving || !amount}
              className="flex-1 bg-indigo-600 text-white py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50">
              {saving ? 'Saving…' : 'Save Expense'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
