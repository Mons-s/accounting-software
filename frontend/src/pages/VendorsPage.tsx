import { useState, useEffect, useCallback } from 'react'
import { api } from '../lib/api'
import { getUser, canDelete } from '../lib/auth'
import { Modal } from '../components/Modal'
import { ConfirmDialog } from '../components/ConfirmDialog'
import type { Vendor, PagedResponse } from '../types'

const WRITE_ROLES = ['owner', 'accountant', 'stock_manager']

const EMPTY_FORM = {
  name: '', gstin: '', pan: '', phone: '', email: '', address: '', state_code: '',
}

export function VendorsPage() {
  const user = getUser()
  const role = user?.role ?? 'viewer'
  const canWriteVendor = WRITE_ROLES.includes(role)

  const [items, setItems]     = useState<Vendor[]>([])
  const [total, setTotal]     = useState(0)
  const [page, setPage]       = useState(1)
  const [q, setQ]             = useState('')
  const [dq, setDq]           = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError]     = useState('')

  const [modalOpen, setModalOpen]  = useState(false)
  const [editing, setEditing]      = useState<Vendor | null>(null)
  const [form, setForm]            = useState({ ...EMPTY_FORM })
  const [saving, setSaving]        = useState(false)
  const [formError, setFormError]  = useState('')

  const [deleteTarget, setDeleteTarget] = useState<Vendor | null>(null)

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
      const res = await api.get<PagedResponse<Vendor>>(`/vendors?${qs}`)
      setItems(res.items); setTotal(res.total)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load')
    } finally { setLoading(false) }
  }, [page, dq])

  useEffect(() => { load() }, [load])

  const openCreate = () => {
    setEditing(null); setForm({ ...EMPTY_FORM }); setFormError(''); setModalOpen(true)
  }
  const openEdit = (v: Vendor) => {
    setEditing(v)
    setForm({
      name:       v.name,
      gstin:      v.gstin ?? '',
      pan:        v.pan ?? '',
      phone:      v.phone ?? '',
      email:      v.email ?? '',
      address:    v.address ?? '',
      state_code: v.state_code ?? '',
    })
    setFormError(''); setModalOpen(true)
  }

  const handleSave = async () => {
    if (!form.name.trim()) { setFormError('Name is required'); return }
    setSaving(true); setFormError('')
    try {
      const payload = {
        name:       form.name.trim(),
        gstin:      form.gstin.trim() || null,
        pan:        form.pan.trim() || null,
        phone:      form.phone.trim() || null,
        email:      form.email.trim() || null,
        address:    form.address.trim() || null,
        state_code: form.state_code.trim() || null,
      }
      if (editing) await api.put(`/vendors/${editing.id}`, payload)
      else         await api.post('/vendors', payload)
      setModalOpen(false); load()
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Save failed')
    } finally { setSaving(false) }
  }

  const handleDelete = async () => {
    if (!deleteTarget) return
    try { await api.delete(`/vendors/${deleteTarget.id}`); setDeleteTarget(null); load() }
    catch { /* ignore */ }
  }

  const totalPages = Math.ceil(total / PAGE_SIZE)

  return (
    <div className="p-6">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-xl font-bold text-slate-800">Vendors</h1>
          <p className="text-slate-400 text-sm mt-0.5">{total} suppliers</p>
        </div>
        {canWriteVendor && (
          <button onClick={openCreate}
            className="flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-lg transition-colors">
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
            </svg>
            Add Vendor
          </button>
        )}
      </div>

      <div className="mb-4">
        <div className="relative max-w-sm">
          <svg className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
          </svg>
          <input type="text" placeholder="Search by name, phone, GSTIN…"
            value={q} onChange={e => { setQ(e.target.value); setPage(1) }}
            className="w-full pl-9 pr-4 py-2 border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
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
                <th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody>
              {loading && items.length === 0 ? (
                <tr><td colSpan={5} className="px-4 py-10 text-center text-slate-400">Loading…</td></tr>
              ) : items.length === 0 ? (
                <tr><td colSpan={5} className="px-4 py-10 text-center text-slate-400">
                  {dq ? 'No vendors match your search.' : 'No vendors yet.'}
                </td></tr>
              ) : items.map(v => (
                <tr key={v.id} className="border-b border-slate-50 hover:bg-slate-50/60 transition-colors">
                  <td className="px-4 py-3 font-medium text-slate-800">{v.name}</td>
                  <td className="px-4 py-3 text-slate-500">{v.phone ?? '—'}</td>
                  <td className="px-4 py-3 text-slate-500 font-mono text-xs">{v.gstin ?? '—'}</td>
                  <td className="px-4 py-3 text-slate-500">{v.state_code ?? '—'}</td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-1 justify-end">
                      {canWriteVendor && (
                        <button onClick={() => openEdit(v)}
                          className="p-1.5 rounded-lg text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 transition-colors">
                          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                              d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
                          </svg>
                        </button>
                      )}
                      {canDelete(role) && (
                        <button onClick={() => setDeleteTarget(v)}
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

      <Modal open={modalOpen} title={editing ? 'Edit Vendor' : 'Add Vendor'} onClose={() => setModalOpen(false)} size="lg">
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
              { key: 'state_code', label: 'State Code',  type: 'text' },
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
              {saving ? 'Saving…' : editing ? 'Save Changes' : 'Add Vendor'}
            </button>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={!!deleteTarget} title="Delete Vendor"
        message={`Delete "${deleteTarget?.name}"? This cannot be undone.`}
        confirmLabel="Delete" danger
        onConfirm={handleDelete} onCancel={() => setDeleteTarget(null)} />
    </div>
  )
}
