import { useEffect, useState } from 'react'

const SECTIONS = [
  '194C', '194J', '194I', '194H', '194A', '194B', '194D',
  '194G', '194IA', '194IB', '194K', '194LA', '194M', '194N',
  '194O', '194Q', '192', '194', '206C', 'Other',
]

const DEFAULT_RATES: Record<string, number> = {
  '192': 0, '194': 10, '194A': 10, '194B': 30, '194C': 2, '194D': 5,
  '194G': 5, '194H': 5, '194I': 10, '194IA': 1, '194IB': 10, '194J': 10,
  '194K': 10, '194LA': 10, '194M': 5, '194N': 2, '194O': 1, '194Q': 0.1,
  '206C': 1, 'Other': 10,
}

interface TDSEntry {
  id: string
  section: string
  deductee_name: string
  deductee_pan: string | null
  payment_date: string
  payment_amount: number
  tds_rate: number
  tds_amount: number
  challan_number: string | null
  deposited_at: string | null
  description: string | null
}

interface Summary {
  total_tds_deducted: number
  total_tds_deposited: number
  pending_deposit: number
  by_section: { section: string; count: number; payment_total: number; tds_total: number }[]
}

const fmt = (n: number) =>
  '₹' + n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export function TDSPage() {
  const [entries, setEntries] = useState<TDSEntry[]>([])
  const [summary, setSummary] = useState<Summary | null>(null)
  const [loading, setLoading] = useState(true)
  const [sectionFilter, setSectionFilter] = useState('')
  const [showModal, setShowModal] = useState(false)
  const [showChallanModal, setShowChallanModal] = useState<TDSEntry | null>(null)
  const [form, setForm] = useState({
    deductee_name: '', deductee_pan: '', section: '194C',
    payment_date: new Date().toISOString().slice(0, 10),
    payment_amount: '', tds_rate: '2', tds_amount: '',
    description: '',
  })
  const [challanForm, setChallanForm] = useState({ challan_number: '', deposited_at: '' })
  const [submitting, setSubmitting] = useState(false)

  const load = async () => {
    setLoading(true)
    const [ents, sum] = await Promise.all([
      fetch(`/tds${sectionFilter ? `?section=${sectionFilter}` : ''}`).then(r => r.json()),
      fetch('/tds/summary').then(r => r.json()),
    ])
    setEntries(Array.isArray(ents) ? ents : [])
    setSummary(sum)
    setLoading(false)
  }

  useEffect(() => { load() }, [sectionFilter])

  const handleSectionChange = (s: string) => {
    setForm(f => ({ ...f, section: s, tds_rate: String(DEFAULT_RATES[s] ?? 10), tds_amount: '' }))
  }

  const handleAmountChange = (amt: string) => {
    const a = parseFloat(amt) || 0
    const r = parseFloat(form.tds_rate) || 0
    setForm(f => ({ ...f, payment_amount: amt, tds_amount: String((a * r / 100).toFixed(2)) }))
  }

  const handleRateChange = (r: string) => {
    const a = parseFloat(form.payment_amount) || 0
    const rate = parseFloat(r) || 0
    setForm(f => ({ ...f, tds_rate: r, tds_amount: String((a * rate / 100).toFixed(2)) }))
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setSubmitting(true)
    try {
      await fetch('/tds', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ...form,
          payment_amount: parseFloat(form.payment_amount),
          tds_rate: parseFloat(form.tds_rate),
          tds_amount: parseFloat(form.tds_amount),
        }),
      })
      setShowModal(false)
      setForm({
        deductee_name: '', deductee_pan: '', section: '194C',
        payment_date: new Date().toISOString().slice(0, 10),
        payment_amount: '', tds_rate: '2', tds_amount: '', description: '',
      })
      await load()
    } finally {
      setSubmitting(false)
    }
  }

  const handleChallanSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!showChallanModal) return
    setSubmitting(true)
    try {
      await fetch(`/tds/${showChallanModal.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(challanForm),
      })
      setShowChallanModal(null)
      await load()
    } finally {
      setSubmitting(false)
    }
  }

  const handleDelete = async (id: string) => {
    if (!confirm('Delete this TDS entry?')) return
    await fetch(`/tds/${id}`, { method: 'DELETE' })
    await load()
  }

  const fmtDate = (d: string | null) =>
    d ? new Date(d).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' }) : '—'

  return (
    <div style={{ padding: 24 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
        <h1 style={{ margin: 0, fontSize: 22, fontWeight: 700 }}>TDS Entries</h1>
        <button
          onClick={() => setShowModal(true)}
          style={{ background: '#2563eb', color: '#fff', border: 'none', borderRadius: 8,
            padding: '8px 18px', cursor: 'pointer', fontWeight: 600 }}
        >
          + New Entry
        </button>
      </div>

      {/* Summary cards */}
      {summary && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3,1fr)', gap: 16, marginBottom: 24 }}>
          {[
            { label: 'Total Deducted', value: summary.total_tds_deducted, color: '#1d4ed8' },
            { label: 'Deposited', value: summary.total_tds_deposited, color: '#16a34a' },
            { label: 'Pending Deposit', value: summary.pending_deposit, color: summary.pending_deposit > 0 ? '#dc2626' : '#6b7280' },
          ].map(c => (
            <div key={c.label} style={{ background: '#f8fafc', borderRadius: 10, padding: '16px 20px',
              border: '1px solid #e2e8f0' }}>
              <div style={{ fontSize: 12, color: '#64748b', marginBottom: 4 }}>{c.label}</div>
              <div style={{ fontSize: 22, fontWeight: 700, color: c.color }}>{fmt(c.value)}</div>
            </div>
          ))}
        </div>
      )}

      {/* Section filter chips */}
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 16 }}>
        {['', ...SECTIONS].map(s => (
          <button
            key={s || 'all'}
            onClick={() => setSectionFilter(s)}
            style={{
              padding: '4px 12px', borderRadius: 20, border: '1px solid #e2e8f0',
              background: sectionFilter === s ? '#1d4ed8' : '#fff',
              color: sectionFilter === s ? '#fff' : '#374151',
              cursor: 'pointer', fontSize: 13,
            }}
          >
            {s || 'All'}
          </button>
        ))}
      </div>

      {loading ? (
        <p style={{ color: '#6b7280' }}>Loading…</p>
      ) : entries.length === 0 ? (
        <div style={{ textAlign: 'center', padding: '60px 0', color: '#6b7280' }}>
          <div style={{ fontSize: 40, marginBottom: 12 }}>📋</div>
          <p>No TDS entries yet. Click <strong>+ New Entry</strong> to record one.</p>
        </div>
      ) : (
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 14 }}>
            <thead>
              <tr style={{ background: '#f1f5f9' }}>
                {['Section', 'Deductee', 'PAN', 'Payment Date', 'Payment Amt', 'TDS Rate', 'TDS Amt', 'Challan', 'Deposited', ''].map(h => (
                  <th key={h} style={{ padding: '10px 12px', textAlign: 'left', fontWeight: 600,
                    color: '#374151', borderBottom: '2px solid #e2e8f0', whiteSpace: 'nowrap' }}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {entries.map(e => (
                <tr key={e.id} style={{ borderBottom: '1px solid #f1f5f9' }}>
                  <td style={{ padding: '10px 12px' }}>
                    <span style={{ background: '#eff6ff', color: '#1d4ed8', borderRadius: 4,
                      padding: '2px 8px', fontSize: 12, fontWeight: 600 }}>{e.section}</span>
                  </td>
                  <td style={{ padding: '10px 12px', fontWeight: 500 }}>{e.deductee_name}</td>
                  <td style={{ padding: '10px 12px', fontFamily: 'monospace', fontSize: 13 }}>
                    {e.deductee_pan || '—'}
                  </td>
                  <td style={{ padding: '10px 12px' }}>{fmtDate(e.payment_date)}</td>
                  <td style={{ padding: '10px 12px', textAlign: 'right' }}>{fmt(e.payment_amount)}</td>
                  <td style={{ padding: '10px 12px', textAlign: 'right' }}>{e.tds_rate}%</td>
                  <td style={{ padding: '10px 12px', textAlign: 'right', fontWeight: 600, color: '#1d4ed8' }}>
                    {fmt(e.tds_amount)}
                  </td>
                  <td style={{ padding: '10px 12px', fontFamily: 'monospace', fontSize: 12 }}>
                    {e.challan_number || <span style={{ color: '#94a3b8' }}>—</span>}
                  </td>
                  <td style={{ padding: '10px 12px' }}>
                    {e.deposited_at ? (
                      <span style={{ color: '#16a34a', fontSize: 12 }}>✓ {fmtDate(e.deposited_at)}</span>
                    ) : (
                      <span style={{ color: '#f59e0b', fontSize: 12 }}>Pending</span>
                    )}
                  </td>
                  <td style={{ padding: '10px 12px' }}>
                    <button
                      onClick={() => { setShowChallanModal(e); setChallanForm({ challan_number: e.challan_number || '', deposited_at: e.deposited_at || '' }) }}
                      style={{ background: 'none', border: '1px solid #e2e8f0', borderRadius: 4,
                        padding: '3px 8px', cursor: 'pointer', fontSize: 12, marginRight: 4 }}
                    >
                      Challan
                    </button>
                    <button
                      onClick={() => handleDelete(e.id)}
                      style={{ background: 'none', border: '1px solid #fee2e2', color: '#dc2626',
                        borderRadius: 4, padding: '3px 8px', cursor: 'pointer', fontSize: 12 }}
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* New Entry Modal */}
      {showModal && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.4)', display: 'flex',
          alignItems: 'center', justifyContent: 'center', zIndex: 1000 }}>
          <div style={{ background: '#fff', borderRadius: 12, padding: 28, width: 500, maxHeight: '90vh',
            overflowY: 'auto', boxShadow: '0 20px 60px rgba(0,0,0,0.2)' }}>
            <h2 style={{ margin: '0 0 20px', fontSize: 18 }}>New TDS Entry</h2>
            <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              <label>
                <span style={{ fontSize: 13, fontWeight: 600, display: 'block', marginBottom: 4 }}>Deductee Name *</span>
                <input required value={form.deductee_name} onChange={e => setForm(f => ({ ...f, deductee_name: e.target.value }))}
                  style={{ width: '100%', padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 6, fontSize: 14, boxSizing: 'border-box' }} />
              </label>
              <label>
                <span style={{ fontSize: 13, fontWeight: 600, display: 'block', marginBottom: 4 }}>PAN</span>
                <input value={form.deductee_pan} onChange={e => setForm(f => ({ ...f, deductee_pan: e.target.value.toUpperCase() }))}
                  maxLength={10} placeholder="ABCDE1234F"
                  style={{ width: '100%', padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 6, fontSize: 14, fontFamily: 'monospace', boxSizing: 'border-box' }} />
              </label>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                <label>
                  <span style={{ fontSize: 13, fontWeight: 600, display: 'block', marginBottom: 4 }}>Section *</span>
                  <select required value={form.section} onChange={e => handleSectionChange(e.target.value)}
                    style={{ width: '100%', padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 6, fontSize: 14 }}>
                    {SECTIONS.map(s => <option key={s}>{s}</option>)}
                  </select>
                </label>
                <label>
                  <span style={{ fontSize: 13, fontWeight: 600, display: 'block', marginBottom: 4 }}>Payment Date *</span>
                  <input required type="date" value={form.payment_date}
                    onChange={e => setForm(f => ({ ...f, payment_date: e.target.value }))}
                    style={{ width: '100%', padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 6, fontSize: 14, boxSizing: 'border-box' }} />
                </label>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 12 }}>
                <label>
                  <span style={{ fontSize: 13, fontWeight: 600, display: 'block', marginBottom: 4 }}>Payment Amt *</span>
                  <input required type="number" min="0" step="0.01" value={form.payment_amount}
                    onChange={e => handleAmountChange(e.target.value)}
                    style={{ width: '100%', padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 6, fontSize: 14, boxSizing: 'border-box' }} />
                </label>
                <label>
                  <span style={{ fontSize: 13, fontWeight: 600, display: 'block', marginBottom: 4 }}>TDS Rate % *</span>
                  <input required type="number" min="0" step="0.01" value={form.tds_rate}
                    onChange={e => handleRateChange(e.target.value)}
                    style={{ width: '100%', padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 6, fontSize: 14, boxSizing: 'border-box' }} />
                </label>
                <label>
                  <span style={{ fontSize: 13, fontWeight: 600, display: 'block', marginBottom: 4 }}>TDS Amount</span>
                  <input type="number" min="0" step="0.01" value={form.tds_amount}
                    onChange={e => setForm(f => ({ ...f, tds_amount: e.target.value }))}
                    style={{ width: '100%', padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 6, fontSize: 14, boxSizing: 'border-box', background: '#f8fafc' }} />
                </label>
              </div>
              <label>
                <span style={{ fontSize: 13, fontWeight: 600, display: 'block', marginBottom: 4 }}>Description</span>
                <input value={form.description} onChange={e => setForm(f => ({ ...f, description: e.target.value }))}
                  style={{ width: '100%', padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 6, fontSize: 14, boxSizing: 'border-box' }} />
              </label>
              <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end', marginTop: 4 }}>
                <button type="button" onClick={() => setShowModal(false)}
                  style={{ padding: '8px 18px', borderRadius: 6, border: '1px solid #e2e8f0',
                    background: '#fff', cursor: 'pointer' }}>Cancel</button>
                <button type="submit" disabled={submitting}
                  style={{ padding: '8px 18px', borderRadius: 6, background: '#2563eb',
                    color: '#fff', border: 'none', cursor: 'pointer', fontWeight: 600 }}>
                  {submitting ? 'Saving…' : 'Save Entry'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Challan Update Modal */}
      {showChallanModal && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.4)', display: 'flex',
          alignItems: 'center', justifyContent: 'center', zIndex: 1000 }}>
          <div style={{ background: '#fff', borderRadius: 12, padding: 28, width: 380,
            boxShadow: '0 20px 60px rgba(0,0,0,0.2)' }}>
            <h2 style={{ margin: '0 0 16px', fontSize: 18 }}>Update Challan Details</h2>
            <p style={{ margin: '0 0 16px', fontSize: 14, color: '#6b7280' }}>
              {showChallanModal.section} · {showChallanModal.deductee_name} · {fmt(showChallanModal.tds_amount)}
            </p>
            <form onSubmit={handleChallanSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              <label>
                <span style={{ fontSize: 13, fontWeight: 600, display: 'block', marginBottom: 4 }}>Challan Number</span>
                <input value={challanForm.challan_number}
                  onChange={e => setChallanForm(f => ({ ...f, challan_number: e.target.value }))}
                  placeholder="e.g. 12345/2024"
                  style={{ width: '100%', padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 6, fontSize: 14, boxSizing: 'border-box' }} />
              </label>
              <label>
                <span style={{ fontSize: 13, fontWeight: 600, display: 'block', marginBottom: 4 }}>Deposited On</span>
                <input type="date" value={challanForm.deposited_at}
                  onChange={e => setChallanForm(f => ({ ...f, deposited_at: e.target.value }))}
                  style={{ width: '100%', padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 6, fontSize: 14, boxSizing: 'border-box' }} />
              </label>
              <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end', marginTop: 4 }}>
                <button type="button" onClick={() => setShowChallanModal(null)}
                  style={{ padding: '8px 18px', borderRadius: 6, border: '1px solid #e2e8f0',
                    background: '#fff', cursor: 'pointer' }}>Cancel</button>
                <button type="submit" disabled={submitting}
                  style={{ padding: '8px 18px', borderRadius: 6, background: '#16a34a',
                    color: '#fff', border: 'none', cursor: 'pointer', fontWeight: 600 }}>
                  {submitting ? 'Saving…' : 'Update'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
