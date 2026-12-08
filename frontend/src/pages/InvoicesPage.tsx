import { useState, useEffect, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { Invoice, PagedResponse } from '../types'
import { canDelete } from '../lib/auth'
import { getUser } from '../lib/auth'
import { ConfirmDialog } from '../components/ConfirmDialog'

function DownloadIcon() {
  return (
    <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
        d="M12 10v6m0 0l-3-3m3 3l3-3M3 17v3a1 1 0 001 1h16a1 1 0 001-1v-3" />
    </svg>
  )
}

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

export function InvoicesPage() {
  const navigate = useNavigate()
  const user = getUser()
  const [invoices, setInvoices] = useState<Invoice[]>([])
  const [total, setTotal]       = useState(0)
  const [page, setPage]         = useState(1)
  const [tab, setTab]           = useState<typeof STATUS_TABS[number]>('all')
  const [q, setQ]               = useState('')
  const [loading, setLoading]   = useState(false)
  const [deleteId, setDeleteId]     = useState<string | null>(null)
  const [pdfLoading, setPdfLoading] = useState<string | null>(null)
  const [error, setError]           = useState('')

  const PAGE_SIZE = 50

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) })
      if (tab !== 'all') params.set('status', tab)
      if (q.trim())      params.set('q', q.trim())
      const data = await api.get<PagedResponse<Invoice>>(`/invoices?${params}`)
      setInvoices(data.items)
      setTotal(data.total)
    } catch (e: any) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }, [page, tab, q])

  useEffect(() => { load() }, [load])

  async function handleDownloadPdf(inv: Invoice) {
    setPdfLoading(inv.id)
    try {
      const filename = `invoice-${inv.invoice_number || inv.id}.pdf`
      await api.download(`/invoices/${inv.id}/pdf`, filename)
    } catch (e: any) {
      setError(e.message)
    } finally {
      setPdfLoading(null)
    }
  }

  async function handleDelete() {
    if (!deleteId) return
    try {
      await api.delete(`/invoices/${deleteId}`)
      setDeleteId(null)
      load()
    } catch (e: any) {
      setError(e.message)
    }
  }

  const totalPages = Math.ceil(total / PAGE_SIZE)

  return (
    <div className="p-6">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-xl font-bold text-slate-800">Invoices</h1>
          <p className="text-sm text-slate-500 mt-0.5">{total} invoices total</p>
        </div>
        <button
          onClick={() => navigate('/invoices/new')}
          className="flex items-center gap-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium px-4 py-2 rounded-lg transition-colors"
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
          </svg>
          New Invoice
        </button>
      </div>

      {error && (
        <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 text-sm rounded-lg">{error}</div>
      )}

      {/* Filter bar */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm mb-4">
        {/* Status tabs */}
        <div className="flex border-b border-slate-100 px-4 gap-1">
          {STATUS_TABS.map(t => (
            <button
              key={t}
              onClick={() => { setTab(t); setPage(1) }}
              className={`py-3 px-3 text-sm font-medium capitalize border-b-2 transition-colors ${
                tab === t
                  ? 'border-indigo-600 text-indigo-600'
                  : 'border-transparent text-slate-500 hover:text-slate-700'
              }`}
            >
              {t}
            </button>
          ))}
        </div>

        {/* Search */}
        <div className="p-3">
          <input
            type="text"
            placeholder="Search by invoice number…"
            value={q}
            onChange={e => { setQ(e.target.value); setPage(1) }}
            className="w-full sm:w-72 px-3 py-1.5 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>
      </div>

      {/* Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 border-b border-slate-200">
            <tr>
              <th className="text-left px-4 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wide">Invoice #</th>
              <th className="text-left px-4 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wide">Date</th>
              <th className="text-left px-4 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wide">Client</th>
              <th className="text-right px-4 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wide">Amount</th>
              <th className="text-center px-4 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wide">Status</th>
              <th className="text-right px-4 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wide">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading && (
              <tr><td colSpan={6} className="text-center py-10 text-slate-400">Loading…</td></tr>
            )}
            {!loading && invoices.length === 0 && (
              <tr>
                <td colSpan={6} className="text-center py-14">
                  <div className="text-slate-400 text-sm">No invoices found</div>
                  <button
                    onClick={() => navigate('/invoices/new')}
                    className="mt-3 text-indigo-600 hover:underline text-sm font-medium"
                  >
                    Create your first invoice →
                  </button>
                </td>
              </tr>
            )}
            {invoices.map(inv => (
              <tr
                key={inv.id}
                onClick={() => navigate(`/invoices/${inv.id}`)}
                className="hover:bg-slate-50 cursor-pointer transition-colors"
              >
                <td className="px-4 py-3 font-medium text-slate-800">
                  {inv.invoice_number ?? <span className="text-slate-400 italic">Draft</span>}
                </td>
                <td className="px-4 py-3 text-slate-600">{inv.invoice_date}</td>
                <td className="px-4 py-3 text-slate-600">{inv.client_name ?? 'Walk-in Customer'}</td>
                <td className="px-4 py-3 text-right font-medium text-slate-800">{fmt(inv.total_amount)}</td>
                <td className="px-4 py-3 text-center">
                  <span className={`inline-block px-2 py-0.5 text-xs font-medium rounded-full capitalize ${STATUS_BADGE[inv.status] ?? ''}`}>
                    {inv.status}
                  </span>
                </td>
                <td className="px-4 py-3 text-right" onClick={e => e.stopPropagation()}>
                  <div className="flex items-center justify-end gap-2">
                    <button
                      onClick={() => navigate(`/invoices/${inv.id}`)}
                      className="text-indigo-600 hover:text-indigo-800 text-xs font-medium"
                    >
                      {inv.status === 'draft' ? 'Edit' : 'View'}
                    </button>
                    <button
                      onClick={() => handleDownloadPdf(inv)}
                      disabled={pdfLoading === inv.id}
                      title="Download PDF"
                      className="text-slate-500 hover:text-slate-700 disabled:opacity-40 flex items-center gap-1"
                    >
                      <DownloadIcon />
                    </button>
                    {canDelete(user?.role ?? '') && inv.status === 'draft' && (
                      <button
                        onClick={() => setDeleteId(inv.id)}
                        className="text-red-500 hover:text-red-700 text-xs font-medium"
                      >
                        Delete
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="flex items-center justify-between px-4 py-3 border-t border-slate-100">
            <span className="text-sm text-slate-500">
              Page {page} of {totalPages}
            </span>
            <div className="flex gap-2">
              <button
                onClick={() => setPage(p => Math.max(1, p - 1))}
                disabled={page === 1}
                className="px-3 py-1 text-sm border border-slate-200 rounded disabled:opacity-40 hover:bg-slate-50"
              >
                Prev
              </button>
              <button
                onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                disabled={page === totalPages}
                className="px-3 py-1 text-sm border border-slate-200 rounded disabled:opacity-40 hover:bg-slate-50"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>

      <ConfirmDialog
        open={!!deleteId}
        title="Delete Invoice"
        message="Delete this draft invoice? This cannot be undone."
        danger
        onConfirm={handleDelete}
        onCancel={() => setDeleteId(null)}
      />
    </div>
  )
}
