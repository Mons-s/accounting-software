import { useState, useEffect, useCallback } from 'react'
import { api } from '../lib/api'
import { FinancialYear } from '../types'
import { getUser } from '../lib/auth'

export function FinancialYearPage() {
  const user = getUser()
  const [years, setYears] = useState<FinancialYear[]>([])
  const [loading, setLoading] = useState(false)
  const [showForm, setShowForm] = useState(false)
  const [toggling, setToggling] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await api.get<FinancialYear[]>('/financial-years')
      setYears(Array.isArray(data) ? data : [])
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  async function toggleLock(id: string) {
    setToggling(id)
    try {
      await api.patch(`/financial-years/${id}/lock`, {})
      load()
    } finally {
      setToggling(null)
    }
  }

  const isOwner = user?.role === 'owner'
  const isAccountant = user?.role === 'accountant'
  const canManage = isOwner || isAccountant

  return (
    <div className="p-6">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-xl font-bold text-slate-800">Financial Years</h1>
          <p className="text-sm text-slate-500 mt-0.5">April 1 – March 31 (Indian FY)</p>
        </div>
        {canManage && (
          <button onClick={() => setShowForm(true)}
            className="bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700">
            + New Financial Year
          </button>
        )}
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-slate-100 overflow-hidden">
        {loading ? (
          <div className="p-12 text-center text-slate-400">Loading…</div>
        ) : years.length === 0 ? (
          <div className="p-12 text-center text-slate-400">
            No financial years created yet. Click the button above to create one.
          </div>
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-slate-50 border-b border-slate-100">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Year</th>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Start Date</th>
                <th className="text-left px-4 py-3 font-medium text-slate-600">End Date</th>
                <th className="text-left px-4 py-3 font-medium text-slate-600">Status</th>
                {canManage && <th className="px-4 py-3"></th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {years.map(fy => (
                <tr key={fy.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-semibold text-slate-800">{fy.year_label}</td>
                  <td className="px-4 py-3">{fy.start_date}</td>
                  <td className="px-4 py-3">{fy.end_date}</td>
                  <td className="px-4 py-3">
                    {fy.is_locked ? (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-red-100 text-red-700">
                        🔒 Locked
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-green-100 text-green-700">
                        🔓 Open
                      </span>
                    )}
                  </td>
                  {canManage && (
                    <td className="px-4 py-3 text-right">
                      <button
                        onClick={() => toggleLock(fy.id)}
                        disabled={toggling === fy.id}
                        className={`text-xs px-3 py-1.5 rounded-lg border font-medium transition-colors disabled:opacity-50 ${
                          fy.is_locked
                            ? 'border-green-300 text-green-700 hover:bg-green-50'
                            : 'border-red-300 text-red-700 hover:bg-red-50'
                        }`}>
                        {toggling === fy.id ? '…' : fy.is_locked ? 'Unlock' : 'Lock'}
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {showForm && (
        <FYFormModal onClose={() => setShowForm(false)} onSaved={() => { setShowForm(false); load() }} />
      )}
    </div>
  )
}

function FYFormModal({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const currentYear = new Date().getFullYear()
  const aprilStart = new Date().getMonth() >= 3 ? currentYear : currentYear - 1
  const [startYear, setStartYear] = useState(String(aprilStart))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  const sy = parseInt(startYear)
  const ey = sy + 1
  const yearLabel = `${sy}-${String(ey).slice(2)}`
  const startDate = `${sy}-04-01`
  const endDate = `${ey}-03-31`

  async function handleSave() {
    setSaving(true); setError('')
    try {
      await api.post('/financial-years', { year_label: yearLabel, start_date: startDate, end_date: endDate })
      onSaved()
    } catch (e: unknown) {
      setError((e as { detail?: string })?.detail ?? 'Failed to create financial year.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-sm p-6">
        <div className="flex items-center justify-between mb-5">
          <h2 className="font-bold text-slate-800">New Financial Year</h2>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-600 text-xl leading-none">×</button>
        </div>
        <div className="space-y-3">
          <div>
            <label className="text-xs text-slate-500 mb-1 block">Starting April Year</label>
            <select value={startYear} onChange={e => setStartYear(e.target.value)}
              className="border border-slate-300 rounded-lg px-3 py-2 text-sm w-full">
              {Array.from({ length: 10 }, (_, i) => aprilStart - 2 + i).map(y => (
                <option key={y} value={y}>{y}</option>
              ))}
            </select>
          </div>
          <div className="bg-slate-50 rounded-lg p-3 text-sm space-y-1">
            <div className="flex justify-between text-slate-600">
              <span>Year Label</span><span className="font-semibold">{yearLabel}</span>
            </div>
            <div className="flex justify-between text-slate-600">
              <span>Period</span><span>{startDate} to {endDate}</span>
            </div>
          </div>
          {error && <p className="text-red-500 text-sm">{error}</p>}
          <div className="flex gap-3 pt-2">
            <button onClick={onClose}
              className="flex-1 border border-slate-300 text-slate-700 py-2 rounded-lg text-sm">Cancel</button>
            <button onClick={handleSave} disabled={saving}
              className="flex-1 bg-indigo-600 text-white py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50">
              {saving ? 'Creating…' : 'Create'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
