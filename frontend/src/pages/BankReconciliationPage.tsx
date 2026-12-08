import { useEffect, useState } from 'react'
import { api } from '../lib/api'

interface Account { id: string; name: string; account_type: string }
interface StatementLine {
  id: string; date: string; description: string; amount: number
  line_type: string; is_matched: boolean; je_id?: string
}
interface JELine {
  id: string; date: string; description: string; debit: number; credit: number; is_reconciled: boolean
}

const fmt = (n: number) => '₹' + Math.abs(n).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const fmtDate = (s: string) => s?.slice(0, 10) || '—'

export function BankReconciliationPage() {
  const [accounts, setAccounts] = useState<Account[]>([])
  const [selectedAccount, setSelectedAccount] = useState('')
  const [month, setMonth] = useState(() => new Date().toISOString().slice(0, 7))
  const [lines, setLines] = useState<StatementLine[]>([])
  const [jelines, setJelines] = useState<JELine[]>([])
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState('')
  const [matchingLine, setMatchingLine] = useState<string | null>(null)

  // Add statement line form
  const [addForm, setAddForm] = useState({ date: '', description: '', amount: '', line_type: 'credit' })
  const [showAdd, setShowAdd] = useState(false)

  useEffect(() => {
    api.get<Account[]>('/bank-recon/accounts').then(setAccounts).catch(() => {})
  }, [])

  const load = async () => {
    if (!selectedAccount) return
    setLoading(true)
    setErr('')
    try {
      const [sl, jl] = await Promise.all([
        api.get<StatementLine[]>(`/bank-recon/statement?ledger_account_id=${selectedAccount}&month=${month}`),
        api.get<JELine[]>(`/bank-recon/journal-entries?ledger_account_id=${selectedAccount}&month=${month}`),
      ])
      setLines(Array.isArray(sl) ? sl : [])
      setJelines(Array.isArray(jl) ? jl : [])
    } catch { setErr('Failed to load data') }
    setLoading(false)
  }

  useEffect(() => { load() }, [selectedAccount, month])

  const matchLine = async (statementId: string, jeId: string) => {
    try {
      await api.post(`/bank-recon/statement/${statementId}/match?je_id=${jeId}`, {})
      setMatchingLine(null)
      load()
    } catch (e: any) { setErr(e?.detail || 'Match failed') }
  }

  const unmatch = async (id: string) => {
    try {
      await api.delete(`/bank-recon/statement/${id}/match`)
      load()
    } catch (e: any) { setErr(e?.detail || 'Unmatch failed') }
  }

  const deleteLine = async (id: string) => {
    try {
      await api.delete(`/bank-recon/statement/${id}`)
      load()
    } catch (e: any) { setErr(e?.detail || 'Delete failed') }
  }

  const addLine = async () => {
    setErr('')
    try {
      await api.post('/bank-recon/statement', {
        ledger_account_id: selectedAccount, ...addForm,
        amount: parseFloat(addForm.amount),
      })
      setAddForm({ date: '', description: '', amount: '', line_type: 'credit' })
      setShowAdd(false)
      load()
    } catch (e: any) { setErr(e?.detail || 'Failed to add line') }
  }

  const matched = lines.filter(l => l.is_matched).length
  const unmatched = lines.filter(l => !l.is_matched).length

  return (
    <div className="p-6 max-w-7xl mx-auto">
      <h1 className="text-2xl font-bold text-gray-900 mb-6">Bank Reconciliation</h1>

      {err && <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">{err}</div>}

      {/* Filters */}
      <div className="bg-white border border-gray-200 rounded-xl p-4 mb-6 flex flex-wrap gap-4 items-end">
        <div>
          <label className="block text-xs font-medium text-gray-600 mb-1">Account</label>
          <select
            value={selectedAccount} onChange={e => setSelectedAccount(e.target.value)}
            className="border border-gray-300 rounded-lg px-3 py-2 text-sm w-56"
          >
            <option value="">Select account…</option>
            {accounts.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-gray-600 mb-1">Month</label>
          <input
            type="month" value={month} onChange={e => setMonth(e.target.value)}
            className="border border-gray-300 rounded-lg px-3 py-2 text-sm"
          />
        </div>
        <button
          onClick={() => setShowAdd(true)}
          className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700"
        >
          + Add Statement Line
        </button>
      </div>

      {/* Stats */}
      {selectedAccount && (
        <div className="grid grid-cols-3 gap-4 mb-6">
          {[
            { label: 'Total Lines', value: String(lines.length) },
            { label: 'Matched', value: String(matched), color: 'text-green-600' },
            { label: 'Unmatched', value: String(unmatched), color: 'text-orange-600' },
          ].map(s => (
            <div key={s.label} className="bg-white border border-gray-200 rounded-xl p-4">
              <div className="text-xs text-gray-500">{s.label}</div>
              <div className={`text-2xl font-bold mt-1 ${s.color || 'text-gray-900'}`}>{s.value}</div>
            </div>
          ))}
        </div>
      )}

      {/* Add form */}
      {showAdd && (
        <div className="bg-indigo-50 border border-indigo-200 rounded-xl p-4 mb-6">
          <h3 className="font-medium mb-3">Add Bank Statement Line</h3>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div>
              <label className="text-xs font-medium text-gray-600">Date</label>
              <input type="date" value={addForm.date} onChange={e => setAddForm(f => ({ ...f, date: e.target.value }))}
                className="mt-1 w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
            </div>
            <div className="col-span-2">
              <label className="text-xs font-medium text-gray-600">Description</label>
              <input type="text" value={addForm.description} onChange={e => setAddForm(f => ({ ...f, description: e.target.value }))}
                className="mt-1 w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" placeholder="Transaction description" />
            </div>
            <div>
              <label className="text-xs font-medium text-gray-600">Amount (₹)</label>
              <input type="number" value={addForm.amount} onChange={e => setAddForm(f => ({ ...f, amount: e.target.value }))}
                className="mt-1 w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" placeholder="0.00" />
            </div>
            <div>
              <label className="text-xs font-medium text-gray-600">Type</label>
              <select value={addForm.line_type} onChange={e => setAddForm(f => ({ ...f, line_type: e.target.value }))}
                className="mt-1 w-full border border-gray-300 rounded-lg px-3 py-2 text-sm">
                <option value="credit">Credit (Deposit)</option>
                <option value="debit">Debit (Withdrawal)</option>
              </select>
            </div>
          </div>
          <div className="mt-3 flex gap-2">
            <button onClick={addLine} className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700">Save</button>
            <button onClick={() => setShowAdd(false)} className="px-4 py-2 bg-white border border-gray-300 rounded-lg text-sm hover:bg-gray-50">Cancel</button>
          </div>
        </div>
      )}

      {loading ? (
        <div className="text-gray-500 text-sm">Loading…</div>
      ) : selectedAccount ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Statement lines */}
          <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
            <div className="px-4 py-3 border-b bg-gray-50 font-semibold text-sm">Bank Statement</div>
            <div className="divide-y max-h-[500px] overflow-y-auto">
              {lines.length === 0 ? (
                <div className="p-6 text-center text-gray-400 text-sm">No statement lines for this period</div>
              ) : lines.map(l => (
                <div key={l.id} className={`p-3 ${l.is_matched ? 'bg-green-50' : ''}`}>
                  <div className="flex justify-between items-start">
                    <div>
                      <div className="text-sm font-medium">{l.description}</div>
                      <div className="text-xs text-gray-500">{fmtDate(l.date)}</div>
                    </div>
                    <div className="text-right">
                      <div className={`text-sm font-semibold ${l.line_type === 'credit' ? 'text-green-600' : 'text-red-600'}`}>
                        {l.line_type === 'credit' ? '+' : '-'}{fmt(l.amount)}
                      </div>
                      {l.is_matched ? (
                        <div className="flex gap-1 mt-1">
                          <span className="text-xs text-green-600">Matched</span>
                          <button onClick={() => unmatch(l.id)} className="text-xs text-gray-400 hover:text-red-500 underline">unmatch</button>
                        </div>
                      ) : (
                        <div className="flex gap-1 mt-1">
                          <button
                            onClick={() => setMatchingLine(matchingLine === l.id ? null : l.id)}
                            className="text-xs text-indigo-600 hover:underline"
                          >
                            {matchingLine === l.id ? 'Cancel' : 'Match'}
                          </button>
                          <button onClick={() => deleteLine(l.id)} className="text-xs text-red-400 hover:underline">del</button>
                        </div>
                      )}
                    </div>
                  </div>
                  {/* JE picker */}
                  {matchingLine === l.id && (
                    <div className="mt-2 bg-white border border-indigo-200 rounded-lg p-2">
                      <div className="text-xs font-medium text-gray-600 mb-2">Select journal entry to match:</div>
                      {jelines.filter(j => !j.is_reconciled).map(j => (
                        <div key={j.id} className="flex justify-between items-center py-1 border-b last:border-0">
                          <div>
                            <div className="text-xs font-medium">{j.description}</div>
                            <div className="text-xs text-gray-500">{fmtDate(j.date)}</div>
                          </div>
                          <div className="flex items-center gap-2">
                            <span className="text-xs text-gray-700">{j.debit ? fmt(j.debit) : fmt(j.credit)}</span>
                            <button
                              onClick={() => matchLine(l.id, j.id)}
                              className="text-xs px-2 py-0.5 bg-indigo-600 text-white rounded hover:bg-indigo-700"
                            >Match</button>
                          </div>
                        </div>
                      ))}
                      {jelines.filter(j => !j.is_reconciled).length === 0 && (
                        <div className="text-xs text-gray-400">No unmatched journal entries</div>
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>

          {/* Journal entries */}
          <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
            <div className="px-4 py-3 border-b bg-gray-50 font-semibold text-sm">Journal Entries</div>
            <div className="divide-y max-h-[500px] overflow-y-auto">
              {jelines.length === 0 ? (
                <div className="p-6 text-center text-gray-400 text-sm">No journal entries for this period</div>
              ) : jelines.map(j => (
                <div key={j.id} className={`p-3 ${j.is_reconciled ? 'bg-green-50' : ''}`}>
                  <div className="flex justify-between">
                    <div>
                      <div className="text-sm font-medium">{j.description}</div>
                      <div className="text-xs text-gray-500">{fmtDate(j.date)}</div>
                    </div>
                    <div className="text-right">
                      {j.debit > 0 && <div className="text-sm text-red-600">Dr {fmt(j.debit)}</div>}
                      {j.credit > 0 && <div className="text-sm text-green-600">Cr {fmt(j.credit)}</div>}
                      {j.is_reconciled && <div className="text-xs text-green-600 mt-0.5">Reconciled</div>}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : (
        <div className="text-center text-gray-400 py-16">Select an account to start reconciliation</div>
      )}
    </div>
  )
}
