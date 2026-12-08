import { useState, useEffect, useCallback } from 'react'
import { api } from '../lib/api'
import { getUser, canDelete } from '../lib/auth'
import { Modal } from '../components/Modal'
import { ConfirmDialog } from '../components/ConfirmDialog'
import type { Client, PagedResponse } from '../types'

const WRITE_ROLES = ['owner', 'accountant', 'cashier']

const EMPTY_FORM = {
  name: '', gstin: '', pan: '', phone: '', email: '', address: '', state_code: '', credit_limit: '',
}

export function ClientsPage() {
  const user = getUser()
  const role = user?.role ?? 'viewer'
  const canWriteClient = WRITE_ROLES.includes(role)

  const [items, setItems]     = useState<Client[]>([])
  const [total, setTotal]     = useState(0)
  const [page, setPage]       = useState(1)
  const [q, setQ]             = useState('')
  const [dq, setDq]           = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError]     = useState('')

  const [modalOpen, setModalOpen]  = useState(false)
  const [editing, setEditing]      = useState<Client | null>(null)
  const [form, setForm]            = useState({ ...EMPTY_FORM })
  const [saving, setSaving]        = useState(false)
  const [formError, setFormError]  = useState('')

  const [deleteTarget, setDeleteTarget] = useState<Client | null>(null)
  const [importing, setImporting]       = useState(false)
  const [importResult, setImportResult] = useState<{ added: number; updated: number; skipped: number; errors: string[] } | null>(null)

  const PAGE_SIZE = 50

  useEffect(() => {
    const t = setTimeout(() => setDq(q), 300)
    return () => clearTimeout(t)
  }, [q])

  const load = useCallback(async () => {
    setLoading(true); setError('')
    try {
      const qs = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) })
      if (dq) qs.set('q', dq)
      const res = await api.get<PagedResponse<Client>>(`/clients?${qs}`)
      setItems(res.items); setTotal(res.total)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load')
    } finally { setLoading(false) }
  }, [page, dq])

  useEffect(() => { load() }, [load])

  const openCreate = () => {
    setEditing(null); setForm({ ...EMPTY_FORM }); setFormError(''); setModalOpen(true)
  }
  const openEdit = (c: Client) => {
    setEditing(c)
    setForm({
      name:         c.name,
      gstin:        c.gstin ?? '',
      pan:          c.pan ?? '',
      phone:        c.phone ?? '',
      email:        c.email ?? '',
      address:      c.address ?? '',
      state_code:   c.state_code ?? '',
      credit_limit: c.credit_limit != null ? String(c.credit_limit) : '',
    })
    setFormError(''); setModalOpen(true)
  }

  const handleSave = async () => {
    if (!form.name.trim()) { setFormError('Name is required'); return }
    setSaving(true); setFormError('')
    try {
      const payload = {
        name:         form.name.trim(),
        gstin:        form.gstin.trim() || null,
        pan:          form.pan.trim() || null,
        phone:        form.phone.trim() || null,
        email:        form.email.trim() || null,
        address:      form.address.trim() || null,
        state_code:   form.state_code.trim() || null,
        credit_limit: form.credit_limit ? parseFloat(form.credit_limit) : null,
      }
      if (editing) await api.put(`/clients/${editing.id}`, payload)
      else         await api.post('/clients', payload)
      setModalOpen(false); load()
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Save failed')
    } finally { setSaving(false) }
  }

  const handleDelete = async () => {
    if (!deleteTarget) return
    try { await api.delete(`/clients/${deleteTarget.id}`); setDeleteTarget(null); load() }
    catch { /* ignore */ }
  }

  const handleImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    e.target.value = ''
    setImporting(true); setImportResult(null)
    try {
      const form = new FormData()
      form.append('file', file)
      const token = localStorage.getItem('token')
      const res = await fetch('/clients/import', {
        method: 'POST',
        headers: token ? { 'Authorization': `Bearer ${token}` } : {},
        body: form,
      })
      if (!res.ok) {
        const b = await res.json().catch(() => ({}))
        throw new Error(b.detail || `HTTP ${res.status}`)
      }
      const result = await res.json()
      setImportResult(result); load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Import failed')
    } finally { setImporting(false) }
  }

  const totalPages = Math.ceil(total / PAGE_SIZE)

  return (
    <div className="p-6">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-xl font-bold text-slate-800">Clients</h1>
          <p className="text-slate-400 text-sm mt-0.5">{total} customers</p>
        </div>
        <div className="flex items-center gap-2">
          {canWriteClient && (
            <>
              <label
                className={`flex items-center gap-1.5 px-3 py-2 border border-slate-200 hover:bg-slate-50 text-slate-600 text-sm font-medium rounded-lg transition-colors cursor-pointer ${importing ? 'opacity-50 pointer-events-none' : ''}`}
                title="Import clients from Excel"
              >
                <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12" />
                </svg>
                {importing ? 'Importing…' : 'Import'}
                <input type="file" accept=".xlsx,.xls" className="hidden" onChange={handleImport} />
              </label>
              <a
                href="/clients/import-template"
                className="flex items-center gap-1.5 px-3 py-2 border border-slate-200 hover:bg-slate-50 text-slate-600 text-sm font-medium rounded-lg transition-colors"
                title="Download Excel template"
                onClick={async e => {
                  e.preventDefault()
                  try { await api.download('/clients/import-template', 'bivault_clients_template.xlsx') } catch { /* ignore */ }
                }}
              >
                <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                </svg>
                Template
              </a>
            </>
          )}
          {canWriteClient && (
            <button
              onClick={openCreate}
              className="flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-lg transition-colors"
            >
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
              </svg>
              Add Client
            </button>
          )}
        </div>
      </div>

      {importResult && (
        <div className="mb-4 p-3 bg-green-50 border border-green-200 text-green-800 text-sm rounded-lg flex items-start justify-between">
          <span>
            Import complete: <b>{importResult.added}</b> added, <b>{importResult.updated}</b> updated, <b>{importResult.skipped}</b> skipped.
            {importResult.errors.length > 0 && (
              <span className="ml-2 text-amber-700">{importResult.errors.length} row error(s).</span>
            )}
          </span>
          <button onClick={() => setImportResult(null)} className="ml-4 text-green-600 hover:text-green-800 font-bold">×</button>
        </div>
      )}

      <div className="mb-4">
        <div className="relative max-w-sm">
          <svg className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
          </svg>
          <input
            type="text" placeholder="Search by name, phone, GSTIN…"
            value={q} onChange={e => { setQ(e.target.value); setPage(1) }}
            className="w-full pl-9 pr-4 py-2 border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-slate-100 overflow-hidden">
        {error && <div className="p-4 bg-red-50 text-red-700 text-sm border-b border-red-100">{error}</div>}
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-100">
                <th className="text-left px-4 py-3 font-semibold text-slate-600">Name</th>
                <th className="text-left px-4 py-3 font-semibold text-slate-600">Phone</th>
                <th className="text-left px-4 py-3 font-semibold text-slate-600">GSTIN</th>
                <th className="text-left px-4 py-3 font-semibold text-slate-600">State</th>
                <th className="text-right px-4 py-3 font-semibold text-slate-600">Credit Limit</th>
                <th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody>
              {loading && items.length === 0 ? (
                <tr><td colSpan={6} className="px-4 py-10 text-center text-slate-400">Loading…</td></tr>
              ) : items.length === 0 ? (
                <tr><td colSpan={6} className="px-4 py-10 text-center text-slate-400">
                  {dq ? 'No clients match your search.' : 'No clients yet.'}
                </td></tr>
              ) : items.map(c => (
                <tr key={c.id} className="border-b border-slate-50 hover:bg-slate-50/60 transition-colors">
                  <td className="px-4 py-3 font-medium text-slate-800">{c.name}</td>
                  <td className="px-4 py-3 text-slate-500">{c.phone ?? '—'}</td>
                  <td className="px-4 py-3 text-slate-500 font-mono text-xs">{c.gstin ?? '—'}</td>
                  <td className="px-4 py-3 text-slate-500">{c.state_code ?? '—'}</td>
                  <td className="px-4 py-3 text-right text-slate-500">
                    {c.credit_limit != null ? '₹' + c.credit_limit.toLocaleString('en-IN') : '—'}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-1 justify-end">
                      {canWriteClient && (
                        <button onClick={() => openEdit(c)}
                          className="p-1.5 rounded-lg text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 transition-colors">
                          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                              d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
                          </svg>
                        </button>
                      )}
                      {canDelete(role) && (
                        <button onClick={() => setDeleteTarget(c)}
                          className="p-1.5 rounded-lg text-slate-400 hover:text-red-600 hover:bg-red-50 transition-colors">
                          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                              d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                          </svg>
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {totalPages > 1 && (
          <div className="flex items-center justify-between px-4 py-3 border-t border-slate-100">
            <span className="text-sm text-slate-500">Page {page} of {totalPages}</span>
            <div className="flex gap-2">
              <button disabled={page <= 1} onClick={() => setPage(p => p - 1)}
                className="px-3 py-1 text-sm border border-slate-200 rounded-lg disabled:opacity-40 hover:bg-slate-50">Previous</button>
              <button disabled={page >= totalPages} onClick={() => setPage(p => p + 1)}
                className="px-3 py-1 text-sm border border-slate-200 rounded-lg disabled:opacity-40 hover:bg-slate-50">Next</button>
            </div>
          </div>
        )}
      </div>

      <Modal open={modalOpen} title={editing ? 'Edit Client' : 'Add Client'} onClose={() => setModalOpen(false)} size="lg">
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div className="col-span-2">
              <label className="block text-sm font-medium text-slate-700 mb-1">Name <span className="text-red-500">*</span></label>
              <input type="text" required autoFocus value={form.name}
                onChange={e => setForm(f => ({ ...f, name: e.target.value }))}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
            </div>
            {[
              { key: 'phone',      label: 'Phone',       type: 'tel' },
              { key: 'email',      label: 'Email',       type: 'email' },
              { key: 'gstin',      label: 'GSTIN',       type: 'text' },
              { key: 'pan',        label: 'PAN',         type: 'text' },
              { key: 'state_code', label: 'State Code (2-digit)', type: 'text' },
              { key: 'credit_limit', label: 'Credit Limit (₹)', type: 'number' },
            ].map(({ key, label, type }) => (
              <div key={key}>
                <label className="block text-sm font-medium text-slate-700 mb-1">{label}</label>
                <input type={type} value={(form as Record<string, string>)[key]}
                  onChange={e => setForm(f => ({ ...f, [key]: e.target.value }))}
                  className="w-full px-3 py-2 border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
              </div>
            ))}
            <div className="col-span-2">
              <label className="block text-sm font-medium text-slate-700 mb-1">Address</label>
              <textarea rows={2} value={form.address}
                onChange={e => setForm(f => ({ ...f, address: e.target.value }))}
                className="w-full px-3 py-2 border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 resize-none" />
            </div>
          </div>
          {formError && <div className="bg-red-50 text-red-700 text-sm px-3 py-2 rounded-lg border border-red-200">{formError}</div>}
          <div className="flex gap-3 pt-2">
            <button onClick={() => setModalOpen(false)}
              className="flex-1 px-4 py-2 text-sm font-medium text-slate-600 bg-slate-100 rounded-lg hover:bg-slate-200 transition-colors">Cancel</button>
            <button onClick={handleSave} disabled={saving}
              className="flex-1 px-4 py-2 text-sm font-medium text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 disabled:opacity-60 transition-colors">
              {saving ? 'Saving…' : editing ? 'Save Changes' : 'Add Client'}
            </button>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={!!deleteTarget} title="Delete Client"
        message={`Delete "${deleteTarget?.name}"? This cannot be undone.`}
        confirmLabel="Delete" danger
        onConfirm={handleDelete} onCancel={() => setDeleteTarget(null)} />
    </div>
  )
}
