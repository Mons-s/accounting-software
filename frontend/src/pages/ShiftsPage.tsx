import { useEffect, useState } from 'react'
import { api } from '../lib/api'

interface Shift {
  id: string
  user_name: string
  branch_id: string
  opened_at: string
  closed_at?: string
  opening_cash: number
  closing_cash?: number
  expected_cash?: number
  discrepancy?: number
  sales_total?: number
  status: 'open' | 'closed'
  notes?: string
}

const fmt = (n: number | undefined | null) =>
  n != null ? '₹' + n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '—'

const fmtDate = (s: string) => new Date(s).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })

export function ShiftsPage() {
  const [current, setCurrent] = useState<Shift | null | 'none'>('none')
  const [shifts, setShifts] = useState<Shift[]>([])
  const [loading, setLoading] = useState(true)
  const [openingCash, setOpeningCash] = useState('')
  const [closingCash, setClosingCash] = useState('')
  const [notes, setNotes] = useState('')
  const [err, setErr] = useState('')

  const load = async () => {
    setLoading(true)
    try {
      const [cur, list] = await Promise.all([
        api.get<Shift | null>('/shifts/current'),
        api.get<Shift[]>('/shifts'),
      ])
      setCurrent(cur ?? null)
      setShifts(Array.isArray(list) ? list : [])
    } catch { /* ignore */ }
    setLoading(false)
  }

  useEffect(() => { load() }, [])

  const openShift = async () => {
    setErr('')
    try {
      await api.post('/shifts/open', { opening_cash: parseFloat(openingCash) || 0, notes })
      setOpeningCash('')
      setNotes('')
      load()
    } catch (e: any) {
      setErr(e?.detail || 'Failed to open shift')
    }
  }

  const closeShift = async (id: string) => {
    setErr('')
    try {
      await api.patch(`/shifts/${id}/close`, { closing_cash: parseFloat(closingCash) || 0 })
      setClosingCash('')
      load()
    } catch (e: any) {
      setErr(e?.detail || 'Failed to close shift')
    }
  }

  if (loading) return <div className="p-8 text-gray-500">Loading shifts…</div>

  return (
    <div className="p-6 max-w-5xl mx-auto">
      <h1 className="text-2xl font-bold text-gray-900 mb-6">Shifts</h1>

      {err && <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">{err}</div>}

      {/* Current shift panel */}
      <div className="bg-white border border-gray-200 rounded-xl p-5 mb-6">
        <h2 className="text-lg font-semibold mb-4">Current Shift</h2>
        {current ? (
          <div>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-4">
              <KPI label="Opened" value={fmtDate(current.opened_at)} />
              <KPI label="Opening Cash" value={fmt(current.opening_cash)} />
              <KPI label="Sales" value={fmt(current.sales_total)} />
              <KPI label="Expected Cash" value={fmt(current.expected_cash)} />
            </div>
            <div className="flex items-end gap-3">
              <div>
                <label className="block text-xs font-medium text-gray-600 mb-1">Closing Cash (₹)</label>
                <input
                  type="number" value={closingCash} onChange={e => setClosingCash(e.target.value)}
                  placeholder="0.00"
                  className="border border-gray-300 rounded-lg px-3 py-2 text-sm w-40"
                />
              </div>
              <button
                onClick={() => closeShift(current.id)}
                className="px-4 py-2 bg-red-600 text-white rounded-lg text-sm font-medium hover:bg-red-700"
              >
                Close Shift
              </button>
            </div>
          </div>
        ) : (
          <div>
            <p className="text-sm text-gray-500 mb-4">No open shift. Start a new shift to begin recording sales.</p>
            <div className="flex items-end gap-3 flex-wrap">
              <div>
                <label className="block text-xs font-medium text-gray-600 mb-1">Opening Cash (₹)</label>
                <input
                  type="number" value={openingCash} onChange={e => setOpeningCash(e.target.value)}
                  placeholder="0.00"
                  className="border border-gray-300 rounded-lg px-3 py-2 text-sm w-40"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-600 mb-1">Notes</label>
                <input
                  type="text" value={notes} onChange={e => setNotes(e.target.value)}
                  placeholder="Optional notes"
                  className="border border-gray-300 rounded-lg px-3 py-2 text-sm w-56"
                />
              </div>
              <button
                onClick={openShift}
                className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700"
              >
                Open Shift
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Shift history */}
      <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
        <div className="px-5 py-4 border-b border-gray-100">
          <h2 className="text-lg font-semibold">Shift History</h2>
        </div>
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-xs font-semibold text-gray-500 uppercase">
            <tr>
              {['Cashier', 'Opened', 'Closed', 'Opening Cash', 'Closing Cash', 'Sales', 'Discrepancy', 'Status'].map(h => (
                <th key={h} className="px-4 py-3 text-left">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {shifts.length === 0 ? (
              <tr><td colSpan={8} className="px-4 py-8 text-center text-gray-400">No shifts yet</td></tr>
            ) : shifts.map(s => (
              <tr key={s.id} className="hover:bg-gray-50">
                <td className="px-4 py-3 font-medium">{s.user_name || '—'}</td>
                <td className="px-4 py-3 text-gray-600">{fmtDate(s.opened_at)}</td>
                <td className="px-4 py-3 text-gray-600">{s.closed_at ? fmtDate(s.closed_at) : '—'}</td>
                <td className="px-4 py-3">{fmt(s.opening_cash)}</td>
                <td className="px-4 py-3">{fmt(s.closing_cash)}</td>
                <td className="px-4 py-3">{fmt(s.sales_total)}</td>
                <td className={`px-4 py-3 font-medium ${s.discrepancy != null && s.discrepancy < 0 ? 'text-red-600' : 'text-green-600'}`}>
                  {fmt(s.discrepancy)}
                </td>
                <td className="px-4 py-3">
                  <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                    s.status === 'open' ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-600'
                  }`}>{s.status}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function KPI({ label, value }: { label: string; value: string }) {
  return (
    <div className="bg-gray-50 rounded-lg p-3">
      <div className="text-xs text-gray-500 mb-1">{label}</div>
      <div className="font-semibold text-gray-900 text-sm">{value}</div>
    </div>
  )
}
