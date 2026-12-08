import { useEffect, useState } from 'react'
import { api } from '../lib/api'

interface Asset {
  id: string; asset_code: string; name: string; category: string
  purchase_date: string; purchase_cost: number; useful_life_months: number
  depreciation_method: string; salvage_value: number
  accumulated_depreciation: number; net_book_value: number
  status: string; disposal_date?: string; disposal_value?: number; notes?: string
}
interface Summary { total_assets: number; active_count: number; disposed_count: number; total_cost: number; total_net_book_value: number }
interface DepEntry { id: string; period_label: string; depreciation_amount: number; entry_date: string }

const fmt = (n: number) => '₹' + n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

const CATEGORIES = ['Land','Building','Plant & Machinery','Vehicle','Furniture & Fixtures','Computer & IT','Office Equipment','Other']

const emptyForm = { name: '', category: 'Other', purchase_date: '', purchase_cost: '', useful_life_months: '60', depreciation_method: 'SLM', salvage_value: '0', notes: '' }

export function FixedAssetsPage() {
  const [summary, setSummary] = useState<Summary | null>(null)
  const [assets, setAssets] = useState<Asset[]>([])
  const [loading, setLoading] = useState(true)
  const [categoryFilter, setCategoryFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [err, setErr] = useState('')

  const [showAdd, setShowAdd] = useState(false)
  const [form, setForm] = useState(emptyForm)

  const [selectedAsset, setSelectedAsset] = useState<Asset | null>(null)
  const [depEntries, setDepEntries] = useState<DepEntry[]>([])
  const [depForm, setDepForm] = useState({ period_label: '', depreciation_amount: '', entry_date: '', notes: '' })
  const [disposeForm, setDisposeForm] = useState({ disposal_date: '', disposal_value: '0' })
  const [showDispose, setShowDispose] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      const params = new URLSearchParams()
      if (categoryFilter) params.set('category', categoryFilter)
      if (statusFilter) params.set('status', statusFilter)
      const [sum, list] = await Promise.all([
        api.get<Summary>('/fixed-assets/summary'),
        api.get<Asset[]>(`/fixed-assets?${params}`),
      ])
      setSummary(sum)
      setAssets(Array.isArray(list) ? list : [])
    } catch { /* ignore */ }
    setLoading(false)
  }

  useEffect(() => { load() }, [categoryFilter, statusFilter])

  const loadDep = async (id: string) => {
    const d = await api.get<DepEntry[]>(`/fixed-assets/${id}/depreciation`)
    setDepEntries(Array.isArray(d) ? d : [])
  }

  const selectAsset = (a: Asset) => {
    setSelectedAsset(a)
    loadDep(a.id)
    setShowDispose(false)
  }

  const addAsset = async () => {
    setErr('')
    try {
      await api.post('/fixed-assets', {
        ...form,
        purchase_cost: parseFloat(form.purchase_cost),
        useful_life_months: parseInt(form.useful_life_months),
        salvage_value: parseFloat(form.salvage_value) || 0,
      })
      setForm(emptyForm)
      setShowAdd(false)
      load()
    } catch (e: any) { setErr(e?.detail || 'Failed to add asset') }
  }

  const addDepreciation = async () => {
    if (!selectedAsset) return
    setErr('')
    try {
      await api.post(`/fixed-assets/${selectedAsset.id}/depreciation`, {
        ...depForm,
        depreciation_amount: parseFloat(depForm.depreciation_amount),
      })
      setDepForm({ period_label: '', depreciation_amount: '', entry_date: '', notes: '' })
      loadDep(selectedAsset.id)
      load()
    } catch (e: any) { setErr(e?.detail || 'Failed to record depreciation') }
  }

  const disposeAsset = async () => {
    if (!selectedAsset) return
    setErr('')
    try {
      await api.post(`/fixed-assets/${selectedAsset.id}/dispose`, {
        ...disposeForm,
        disposal_value: parseFloat(disposeForm.disposal_value) || 0,
      })
      setSelectedAsset(null)
      setShowDispose(false)
      load()
    } catch (e: any) { setErr(e?.detail || 'Failed to dispose asset') }
  }

  return (
    <div className="p-6 max-w-7xl mx-auto">
      <div className="flex justify-between items-center mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Fixed Assets</h1>
        <button onClick={() => setShowAdd(true)}
          className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700">
          + Add Asset
        </button>
      </div>

      {err && <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">{err}</div>}

      {/* Summary KPIs */}
      {summary && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
          {[
            { label: 'Total Assets', value: String(summary.total_assets) },
            { label: 'Active', value: String(summary.active_count), color: 'text-green-600' },
            { label: 'Disposed', value: String(summary.disposed_count), color: 'text-gray-500' },
            { label: 'Total Cost', value: fmt(summary.total_cost) },
            { label: 'Net Book Value', value: fmt(summary.total_net_book_value), color: 'text-indigo-600' },
          ].map(k => (
            <div key={k.label} className="bg-white border border-gray-200 rounded-xl p-4">
              <div className="text-xs text-gray-500">{k.label}</div>
              <div className={`font-bold text-lg mt-1 ${k.color || 'text-gray-900'}`}>{k.value}</div>
            </div>
          ))}
        </div>
      )}

      {/* Add asset form */}
      {showAdd && (
        <div className="bg-indigo-50 border border-indigo-200 rounded-xl p-5 mb-6">
          <h3 className="font-semibold mb-4">Add New Asset</h3>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
            {[
              { label: 'Asset Name', key: 'name', type: 'text', placeholder: 'e.g. MacBook Pro' },
              { label: 'Purchase Date', key: 'purchase_date', type: 'date' },
              { label: 'Purchase Cost (₹)', key: 'purchase_cost', type: 'number', placeholder: '0.00' },
              { label: 'Useful Life (months)', key: 'useful_life_months', type: 'number', placeholder: '60' },
              { label: 'Salvage Value (₹)', key: 'salvage_value', type: 'number', placeholder: '0.00' },
            ].map(f => (
              <div key={f.key}>
                <label className="text-xs font-medium text-gray-600">{f.label}</label>
                <input type={f.type} placeholder={f.placeholder} value={(form as any)[f.key]}
                  onChange={e => setForm(p => ({ ...p, [f.key]: e.target.value }))}
                  className="mt-1 w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
              </div>
            ))}
            <div>
              <label className="text-xs font-medium text-gray-600">Category</label>
              <select value={form.category} onChange={e => setForm(p => ({ ...p, category: e.target.value }))}
                className="mt-1 w-full border border-gray-300 rounded-lg px-3 py-2 text-sm">
                {CATEGORIES.map(c => <option key={c}>{c}</option>)}
              </select>
            </div>
            <div>
              <label className="text-xs font-medium text-gray-600">Depreciation Method</label>
              <select value={form.depreciation_method} onChange={e => setForm(p => ({ ...p, depreciation_method: e.target.value }))}
                className="mt-1 w-full border border-gray-300 rounded-lg px-3 py-2 text-sm">
                <option value="SLM">SLM (Straight Line)</option>
                <option value="WDV">WDV (Written Down Value)</option>
              </select>
            </div>
          </div>
          <div className="mt-3 flex gap-2">
            <button onClick={addAsset} className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700">Save Asset</button>
            <button onClick={() => setShowAdd(false)} className="px-4 py-2 bg-white border border-gray-300 rounded-lg text-sm hover:bg-gray-50">Cancel</button>
          </div>
        </div>
      )}

      {/* Filters + table */}
      <div className="flex gap-3 mb-4 flex-wrap">
        <select value={categoryFilter} onChange={e => setCategoryFilter(e.target.value)}
          className="border border-gray-300 rounded-lg px-3 py-2 text-sm">
          <option value="">All Categories</option>
          {CATEGORIES.map(c => <option key={c}>{c}</option>)}
        </select>
        <select value={statusFilter} onChange={e => setStatusFilter(e.target.value)}
          className="border border-gray-300 rounded-lg px-3 py-2 text-sm">
          <option value="">All Status</option>
          <option value="Active">Active</option>
          <option value="Disposed">Disposed</option>
          <option value="Written Off">Written Off</option>
        </select>
      </div>

      <div className="flex gap-6">
        {/* Asset list */}
        <div className="flex-1 bg-white border border-gray-200 rounded-xl overflow-hidden">
          {loading ? (
            <div className="p-8 text-center text-gray-400">Loading…</div>
          ) : (
            <table className="w-full text-sm">
              <thead className="bg-gray-50 text-xs font-semibold text-gray-500 uppercase">
                <tr>{['Code', 'Name', 'Category', 'Cost', 'NBV', 'Status'].map(h => (
                  <th key={h} className="px-4 py-3 text-left">{h}</th>
                ))}</tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {assets.length === 0 ? (
                  <tr><td colSpan={6} className="px-4 py-8 text-center text-gray-400">No assets found</td></tr>
                ) : assets.map(a => (
                  <tr key={a.id} onClick={() => selectAsset(a)}
                    className={`hover:bg-gray-50 cursor-pointer ${selectedAsset?.id === a.id ? 'bg-indigo-50' : ''}`}>
                    <td className="px-4 py-3 font-mono text-xs">{a.asset_code}</td>
                    <td className="px-4 py-3 font-medium">{a.name}</td>
                    <td className="px-4 py-3 text-gray-600">{a.category}</td>
                    <td className="px-4 py-3">{fmt(a.purchase_cost)}</td>
                    <td className="px-4 py-3 font-semibold text-indigo-700">{fmt(a.net_book_value)}</td>
                    <td className="px-4 py-3">
                      <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                        a.status === 'Active' ? 'bg-green-100 text-green-700' :
                        a.status === 'Disposed' ? 'bg-gray-100 text-gray-500' : 'bg-red-100 text-red-600'
                      }`}>{a.status}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        {/* Detail panel */}
        {selectedAsset && (
          <div className="w-80 bg-white border border-gray-200 rounded-xl p-4 shrink-0">
            <div className="flex justify-between items-start mb-3">
              <div>
                <div className="font-semibold">{selectedAsset.name}</div>
                <div className="text-xs text-gray-500">{selectedAsset.asset_code} · {selectedAsset.category}</div>
              </div>
              <button onClick={() => setSelectedAsset(null)} className="text-gray-400 hover:text-gray-600">✕</button>
            </div>
            <div className="text-xs space-y-1 mb-4">
              {[
                ['Purchase Date', selectedAsset.purchase_date],
                ['Cost', fmt(selectedAsset.purchase_cost)],
                ['Depreciation', selectedAsset.depreciation_method],
                ['Useful Life', `${selectedAsset.useful_life_months} months`],
                ['Accum. Dep.', fmt(selectedAsset.accumulated_depreciation)],
                ['Net Book Value', fmt(selectedAsset.net_book_value)],
              ].map(([l, v]) => (
                <div key={l} className="flex justify-between">
                  <span className="text-gray-500">{l}</span>
                  <span className="font-medium">{v}</span>
                </div>
              ))}
            </div>

            {selectedAsset.status === 'Active' && (
              <>
                {/* Add depreciation */}
                <div className="border-t pt-3 mb-3">
                  <div className="text-xs font-semibold text-gray-600 mb-2">Record Depreciation</div>
                  <input type="text" placeholder="Period (e.g. 2024-Q1)" value={depForm.period_label}
                    onChange={e => setDepForm(p => ({ ...p, period_label: e.target.value }))}
                    className="w-full border border-gray-300 rounded px-2 py-1.5 text-xs mb-1" />
                  <input type="number" placeholder="Amount (₹)" value={depForm.depreciation_amount}
                    onChange={e => setDepForm(p => ({ ...p, depreciation_amount: e.target.value }))}
                    className="w-full border border-gray-300 rounded px-2 py-1.5 text-xs mb-1" />
                  <input type="date" value={depForm.entry_date}
                    onChange={e => setDepForm(p => ({ ...p, entry_date: e.target.value }))}
                    className="w-full border border-gray-300 rounded px-2 py-1.5 text-xs mb-2" />
                  <button onClick={addDepreciation}
                    className="w-full px-3 py-1.5 bg-indigo-600 text-white rounded text-xs font-medium hover:bg-indigo-700">
                    Record
                  </button>
                </div>
                {/* Dispose */}
                <div className="border-t pt-3">
                  <button onClick={() => setShowDispose(v => !v)}
                    className="w-full px-3 py-1.5 bg-red-50 text-red-600 border border-red-200 rounded text-xs font-medium hover:bg-red-100">
                    Dispose Asset
                  </button>
                  {showDispose && (
                    <div className="mt-2">
                      <input type="date" placeholder="Disposal date" value={disposeForm.disposal_date}
                        onChange={e => setDisposeForm(p => ({ ...p, disposal_date: e.target.value }))}
                        className="w-full border border-gray-300 rounded px-2 py-1.5 text-xs mb-1" />
                      <input type="number" placeholder="Disposal value (₹)" value={disposeForm.disposal_value}
                        onChange={e => setDisposeForm(p => ({ ...p, disposal_value: e.target.value }))}
                        className="w-full border border-gray-300 rounded px-2 py-1.5 text-xs mb-2" />
                      <button onClick={disposeAsset}
                        className="w-full px-3 py-1.5 bg-red-600 text-white rounded text-xs font-medium hover:bg-red-700">
                        Confirm Disposal
                      </button>
                    </div>
                  )}
                </div>
              </>
            )}

            {/* Depreciation history */}
            {depEntries.length > 0 && (
              <div className="border-t pt-3 mt-3">
                <div className="text-xs font-semibold text-gray-600 mb-2">Depreciation History</div>
                <div className="space-y-1">
                  {depEntries.map(d => (
                    <div key={d.id} className="flex justify-between text-xs">
                      <span className="text-gray-600">{d.period_label}</span>
                      <span className="font-medium">{fmt(d.depreciation_amount)}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
