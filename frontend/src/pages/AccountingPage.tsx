import { useState, useEffect, useCallback } from 'react'
import { api } from '../lib/api'
import { LedgerAccount, JournalEntry } from '../types'

type Tab = 'ledger' | 'journal' | 'trial'

function fmt(n: number) {
  return '₹' + n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

const ACCOUNT_TYPE_COLOR: Record<string, string> = {
  asset: 'bg-blue-100 text-blue-700',
  liability: 'bg-red-100 text-red-700',
  equity: 'bg-purple-100 text-purple-700',
  income: 'bg-green-100 text-green-700',
  expense: 'bg-amber-100 text-amber-700',
}

export function AccountingPage() {
  const [tab, setTab] = useState<Tab>('ledger')

  return (
    <div className="p-6">
      <h1 className="text-xl font-bold text-slate-800 mb-6">Accounting</h1>

      <div className="flex gap-1 mb-6 border-b border-slate-200">
        {([['ledger', 'Ledger Accounts'], ['journal', 'Journal Entries'], ['trial', 'Trial Balance']] as [Tab, string][]).map(([t, label]) => (
          <button key={t} onClick={() => setTab(t)}
            className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
              tab === t
                ? 'border-indigo-600 text-indigo-600'
                : 'border-transparent text-slate-500 hover:text-slate-700'
            }`}>
            {label}
          </button>
        ))}
      </div>

      {tab === 'ledger' && <LedgerTab />}
      {tab === 'journal' && <JournalTab />}
      {tab === 'trial' && <TrialBalanceTab />}
    </div>
  )
}

function LedgerTab() {
  const [accounts, setAccounts] = useState<LedgerAccount[]>([])
  const [loading, setLoading] = useState(false)
  const [accountType, setAccountType] = useState('')
  const [q, setQ] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = new URLSearchParams()
      if (accountType) params.set('account_type', accountType)
      if (q) params.set('q', q)
      const data = await api.get<LedgerAccount[]>(`/accounting/ledger-accounts?${params}`)
      setAccounts(Array.isArray(data) ? data : [])
    } finally {
      setLoading(false)
    }
  }, [accountType, q])

  useEffect(() => { load() }, [load])

  const groups = accounts.reduce<Record<string, LedgerAccount[]>>((acc, a) => {
    const k = a.account_type
    if (!acc[k]) acc[k] = []
    acc[k].push(a)
    return acc
  }, {})

  return (
    <div>
      <div className="flex gap-3 mb-4">
        <input type="text" placeholder="Search accounts…" value={q} onChange={e => setQ(e.target.value)}
          className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-60 focus:ring-2 focus:ring-indigo-500" />
        <select value={accountType} onChange={e => setAccountType(e.target.value)}
          className="border border-slate-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500">
          <option value="">All Types</option>
          {['asset', 'liability', 'equity', 'income', 'expense'].map(t =>
            <option key={t} value={t}>{t.charAt(0).toUpperCase() + t.slice(1)}</option>
          )}
        </select>
      </div>

      {loading ? (
        <div className="p-12 text-center text-slate-400">Loading…</div>
      ) : accounts.length === 0 ? (
        <div className="p-12 text-center text-slate-400">No ledger accounts found.</div>
      ) : (
        <div className="space-y-4">
          {Object.entries(groups).map(([type, accs]) => (
            <div key={type} className="bg-white rounded-xl shadow-sm border border-slate-100 overflow-hidden">
              <div className="bg-slate-50 px-4 py-2 border-b border-slate-100 flex items-center gap-2">
                <span className={`px-2 py-0.5 rounded-full text-xs font-medium capitalize ${ACCOUNT_TYPE_COLOR[type] ?? 'bg-slate-100 text-slate-600'}`}>
                  {type}
                </span>
                <span className="text-xs text-slate-400">{accs.length} accounts</span>
              </div>
              <table className="w-full text-sm">
                <tbody className="divide-y divide-slate-50">
                  {accs.map(a => (
                    <tr key={a.id} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5 font-medium text-slate-800">{a.name}</td>
                      <td className="px-4 py-2.5 text-slate-500 text-xs">{a.group_name || '—'}</td>
                      <td className="px-4 py-2.5 text-right text-xs text-slate-500">
                        {a.opening_balance !== 0 ? fmt(a.opening_balance) : '—'}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        {a.is_system && (
                          <span className="text-xs bg-slate-100 text-slate-500 px-1.5 py-0.5 rounded">System</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function JournalTab() {
  const [entries, setEntries] = useState<JournalEntry[]>([])
  const [loading, setLoading] = useState(false)
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [expanded, setExpanded] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = new URLSearchParams({ limit: '50' })
      if (fromDate) params.set('from_date', fromDate)
      if (toDate) params.set('to_date', toDate)
      const data = await api.get<JournalEntry[]>(`/accounting/journal-entries?${params}`)
      setEntries(Array.isArray(data) ? data : [])
    } finally {
      setLoading(false)
    }
  }, [fromDate, toDate])

  useEffect(() => { load() }, [load])

  return (
    <div>
      <div className="flex gap-3 mb-4">
        <div>
          <label className="text-xs text-slate-500 mr-1">From</label>
          <input type="date" value={fromDate} onChange={e => setFromDate(e.target.value)}
            className="border border-slate-300 rounded-lg px-3 py-2 text-sm" />
        </div>
        <div>
          <label className="text-xs text-slate-500 mr-1">To</label>
          <input type="date" value={toDate} onChange={e => setToDate(e.target.value)}
            className="border border-slate-300 rounded-lg px-3 py-2 text-sm" />
        </div>
      </div>

      {loading ? (
        <div className="p-12 text-center text-slate-400">Loading…</div>
      ) : entries.length === 0 ? (
        <div className="p-12 text-center text-slate-400">No journal entries found.</div>
      ) : (
        <div className="space-y-2">
          {entries.map(je => {
            const totalDr = je.lines.reduce((s, l) => s + l.debit, 0)
            return (
              <div key={je.id} className="bg-white rounded-xl shadow-sm border border-slate-100 overflow-hidden">
                <button className="w-full flex items-center justify-between px-4 py-3 hover:bg-slate-50"
                  onClick={() => setExpanded(expanded === je.id ? null : je.id)}>
                  <div className="flex items-center gap-3">
                    <span className="text-sm font-medium text-slate-800">{je.entry_date}</span>
                    {je.ref_type && (
                      <span className="text-xs bg-indigo-50 text-indigo-600 px-2 py-0.5 rounded">{je.ref_type}</span>
                    )}
                    <span className="text-sm text-slate-500">{je.narration || '—'}</span>
                  </div>
                  <div className="flex items-center gap-3 text-sm">
                    <span className="font-medium text-slate-700">{fmt(totalDr)}</span>
                    <span className="text-slate-400">{expanded === je.id ? '▲' : '▼'}</span>
                  </div>
                </button>
                {expanded === je.id && (
                  <div className="border-t border-slate-100">
                    <table className="w-full text-xs">
                      <thead className="bg-slate-50">
                        <tr>
                          <th className="text-left px-4 py-2 text-slate-500">Account</th>
                          <th className="text-right px-4 py-2 text-slate-500">Debit</th>
                          <th className="text-right px-4 py-2 text-slate-500">Credit</th>
                        </tr>
                      </thead>
                      <tbody>
                        {je.lines.map(l => (
                          <tr key={l.id} className="border-t border-slate-50">
                            <td className="px-4 py-1.5 text-slate-700">{l.account_id}</td>
                            <td className="px-4 py-1.5 text-right font-medium">{l.debit ? fmt(l.debit) : '—'}</td>
                            <td className="px-4 py-1.5 text-right font-medium">{l.credit ? fmt(l.credit) : '—'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

function TrialBalanceTab() {
  const [rows, setRows] = useState<{ account_id: string; name: string; account_type: string; total_debit: number; total_credit: number; balance: number }[]>([])
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    setLoading(true)
    api.get<typeof rows>('/accounting/trial-balance')
      .then(data => setRows(Array.isArray(data) ? data : []))
      .finally(() => setLoading(false))
  }, [])

  const totalDr = rows.reduce((s, r) => s + r.total_debit, 0)
  const totalCr = rows.reduce((s, r) => s + r.total_credit, 0)

  return loading ? (
    <div className="p-12 text-center text-slate-400">Loading…</div>
  ) : rows.length === 0 ? (
    <div className="p-12 text-center text-slate-400">No data yet. Journal entries will appear here once recorded.</div>
  ) : (
    <div className="bg-white rounded-xl shadow-sm border border-slate-100 overflow-hidden">
      <table className="w-full text-sm">
        <thead className="bg-slate-50 border-b border-slate-100">
          <tr>
            <th className="text-left px-4 py-3 font-medium text-slate-600">Account</th>
            <th className="text-left px-4 py-3 font-medium text-slate-600">Type</th>
            <th className="text-right px-4 py-3 font-medium text-slate-600">Debit</th>
            <th className="text-right px-4 py-3 font-medium text-slate-600">Credit</th>
            <th className="text-right px-4 py-3 font-medium text-slate-600">Balance</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-50">
          {rows.map(r => (
            <tr key={r.account_id} className="hover:bg-slate-50">
              <td className="px-4 py-2.5 font-medium text-slate-800">{r.name}</td>
              <td className="px-4 py-2.5">
                <span className={`px-2 py-0.5 rounded-full text-xs capitalize ${ACCOUNT_TYPE_COLOR[r.account_type] ?? 'bg-slate-100 text-slate-600'}`}>
                  {r.account_type}
                </span>
              </td>
              <td className="px-4 py-2.5 text-right">{fmt(r.total_debit)}</td>
              <td className="px-4 py-2.5 text-right">{fmt(r.total_credit)}</td>
              <td className={`px-4 py-2.5 text-right font-semibold ${r.balance >= 0 ? 'text-blue-700' : 'text-red-700'}`}>
                {fmt(Math.abs(r.balance))} {r.balance < 0 ? 'Cr' : 'Dr'}
              </td>
            </tr>
          ))}
        </tbody>
        <tfoot className="bg-slate-50 border-t-2 border-slate-200">
          <tr>
            <td colSpan={2} className="px-4 py-3 font-bold text-slate-700">Total</td>
            <td className="px-4 py-3 text-right font-bold">{fmt(totalDr)}</td>
            <td className="px-4 py-3 text-right font-bold">{fmt(totalCr)}</td>
            <td className={`px-4 py-3 text-right font-bold ${Math.abs(totalDr - totalCr) < 0.01 ? 'text-green-700' : 'text-red-700'}`}>
              {Math.abs(totalDr - totalCr) < 0.01 ? '✓ Balanced' : fmt(Math.abs(totalDr - totalCr))}
            </td>
          </tr>
        </tfoot>
      </table>
    </div>
  )
}
