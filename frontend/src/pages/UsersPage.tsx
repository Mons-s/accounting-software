import { useState, useEffect, useCallback } from 'react'
import { api } from '../lib/api'
import { getUser } from '../lib/auth'
import { Modal } from '../components/Modal'
import type { OrgUser } from '../types'

const ROLES = [
  { value: 'owner',          label: 'Owner',          color: 'bg-indigo-100 text-indigo-700' },
  { value: 'accountant',     label: 'Accountant',     color: 'bg-blue-100 text-blue-700' },
  { value: 'branch_manager', label: 'Branch Manager', color: 'bg-purple-100 text-purple-700' },
  { value: 'cashier',        label: 'Cashier',        color: 'bg-green-100 text-green-700' },
  { value: 'stock_manager',  label: 'Stock Manager',  color: 'bg-amber-100 text-amber-700' },
  { value: 'viewer',         label: 'Viewer',         color: 'bg-slate-100 text-slate-600' },
]

const roleColor = (r: string) => ROLES.find(x => x.value === r)?.color ?? 'bg-slate-100 text-slate-600'
const roleLabel = (r: string) => ROLES.find(x => x.value === r)?.label ?? r

const EMPTY_CREATE = { name: '', email: '', password: '', role: 'cashier' }
const EMPTY_EDIT   = { name: '', email: '', role: '', is_active: 1 }

export function UsersPage() {
  const me = getUser()

  const [users, setUsers]     = useState<OrgUser[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError]     = useState('')
  const [q, setQ]             = useState('')
  const [roleFilter, setRoleFilter] = useState('')

  // Create modal
  const [createOpen, setCreateOpen]   = useState(false)
  const [createForm, setCreateForm]   = useState({ ...EMPTY_CREATE })
  const [createError, setCreateError] = useState('')
  const [creating, setCreating]       = useState(false)
  const [showPw, setShowPw]           = useState(false)

  // Edit modal
  const [editTarget, setEditTarget]   = useState<OrgUser | null>(null)
  const [editForm, setEditForm]       = useState({ ...EMPTY_EDIT })
  const [editError, setEditError]     = useState('')
  const [saving, setSaving]           = useState(false)

  // Reset password modal
  const [resetTarget, setResetTarget] = useState<OrgUser | null>(null)
  const [newPw, setNewPw]             = useState('')
  const [resetError, setResetError]   = useState('')
  const [resetting, setResetting]     = useState(false)

  const load = useCallback(async () => {
    setLoading(true); setError('')
    try {
      const qs = new URLSearchParams()
      if (q) qs.set('q', q)
      if (roleFilter) qs.set('role', roleFilter)
      const res = await api.get<OrgUser[]>(`/users?${qs}`)
      setUsers(res)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load users')
    } finally { setLoading(false) }
  }, [q, roleFilter])

  useEffect(() => { load() }, [load])

  // ── Create ─────────────────────────────────────────────────────────────────

  const handleCreate = async () => {
    if (!createForm.name.trim())  { setCreateError('Name is required'); return }
    if (!createForm.email.trim()) { setCreateError('Email is required'); return }
    if (createForm.password.length < 6) { setCreateError('Password must be at least 6 characters'); return }
    setCreating(true); setCreateError('')
    try {
      await api.post('/users', createForm)
      setCreateOpen(false)
      setCreateForm({ ...EMPTY_CREATE })
      await load()
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : 'Failed to create user')
    } finally { setCreating(false) }
  }

  // ── Edit ───────────────────────────────────────────────────────────────────

  const openEdit = (u: OrgUser) => {
    setEditTarget(u)
    setEditForm({ name: u.name, email: u.email ?? '', role: u.role, is_active: u.is_active })
    setEditError('')
  }

  const handleEdit = async () => {
    if (!editTarget) return
    if (!editForm.name.trim()) { setEditError('Name is required'); return }
    setSaving(true); setEditError('')
    try {
      await api.patch(`/users/${editTarget.id}`, editForm)
      setEditTarget(null)
      await load()
    } catch (err) {
      setEditError(err instanceof Error ? err.message : 'Failed to update user')
    } finally { setSaving(false) }
  }

  // ── Reset password ─────────────────────────────────────────────────────────

  const handleReset = async () => {
    if (!resetTarget) return
    if (newPw.length < 6) { setResetError('Password must be at least 6 characters'); return }
    setResetting(true); setResetError('')
    try {
      await api.post(`/users/${resetTarget.id}/reset-password`, { password: newPw })
      setResetTarget(null)
      setNewPw('')
    } catch (err) {
      setResetError(err instanceof Error ? err.message : 'Failed to reset password')
    } finally { setResetting(false) }
  }

  // ── Roles available to assign based on caller's role ──────────────────────
  const callerRole = me?.role ?? 'viewer'
  const assignableRoles = callerRole === 'owner'
    ? ROLES
    : ROLES.filter(r => r.value !== 'owner' && r.value !== 'accountant')

  return (
    <div className="p-6 max-w-5xl mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">Users</h1>
          <p className="text-sm text-slate-500 mt-0.5">Manage staff accounts and roles</p>
        </div>
        <button
          onClick={() => { setCreateForm({ ...EMPTY_CREATE }); setCreateError(''); setCreateOpen(true) }}
          className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700 transition"
        >
          + New User
        </button>
      </div>

      {/* Filters */}
      <div className="flex gap-3 mb-5">
        <input
          value={q}
          onChange={e => setQ(e.target.value)}
          placeholder="Search by name or email…"
          className="flex-1 border border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-300"
        />
        <select
          value={roleFilter}
          onChange={e => setRoleFilter(e.target.value)}
          className="border border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-300"
        >
          <option value="">All roles</option>
          {ROLES.map(r => <option key={r.value} value={r.value}>{r.label}</option>)}
        </select>
      </div>

      {error && (
        <div className="mb-4 px-4 py-3 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">{error}</div>
      )}

      {/* Table */}
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 border-b border-slate-200">
            <tr>
              <th className="text-left px-4 py-3 font-medium text-slate-600">Name</th>
              <th className="text-left px-4 py-3 font-medium text-slate-600">Email</th>
              <th className="text-left px-4 py-3 font-medium text-slate-600">Role</th>
              <th className="text-left px-4 py-3 font-medium text-slate-600">Branch</th>
              <th className="text-left px-4 py-3 font-medium text-slate-600">Status</th>
              <th className="px-4 py-3" />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading ? (
              <tr><td colSpan={6} className="text-center py-10 text-slate-400">Loading…</td></tr>
            ) : users.length === 0 ? (
              <tr><td colSpan={6} className="text-center py-10 text-slate-400">No users found</td></tr>
            ) : users.map(u => (
              <tr key={u.id} className="hover:bg-slate-50 transition">
                <td className="px-4 py-3 font-medium text-slate-800">
                  {u.name}
                  {u.id === me?.user_id && (
                    <span className="ml-2 text-xs text-indigo-500 font-normal">(you)</span>
                  )}
                </td>
                <td className="px-4 py-3 text-slate-600">{u.email ?? '—'}</td>
                <td className="px-4 py-3">
                  <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${roleColor(u.role)}`}>
                    {roleLabel(u.role)}
                  </span>
                </td>
                <td className="px-4 py-3 text-slate-600">{u.branch_name ?? '—'}</td>
                <td className="px-4 py-3">
                  {u.is_active ? (
                    <span className="text-green-600 font-medium">Active</span>
                  ) : (
                    <span className="text-red-500 font-medium">Inactive</span>
                  )}
                </td>
                <td className="px-4 py-3">
                  <div className="flex gap-2 justify-end">
                    <button
                      onClick={() => openEdit(u)}
                      className="text-xs px-2 py-1 rounded border border-slate-200 text-slate-600 hover:bg-slate-100 transition"
                    >Edit</button>
                    <button
                      onClick={() => { setResetTarget(u); setNewPw(''); setResetError('') }}
                      className="text-xs px-2 py-1 rounded border border-slate-200 text-slate-600 hover:bg-slate-100 transition"
                    >Reset PW</button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* ── Create modal ──────────────────────────────────────────────────────── */}
      <Modal isOpen={createOpen} onClose={() => setCreateOpen(false)} title="New User">
        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Full name *</label>
            <input
              value={createForm.name}
              onChange={e => setCreateForm(f => ({ ...f, name: e.target.value }))}
              className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-300"
              placeholder="e.g. Ravi Kumar"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Email *</label>
            <input
              type="email"
              value={createForm.email}
              onChange={e => setCreateForm(f => ({ ...f, email: e.target.value }))}
              className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-300"
              placeholder="ravi@example.com"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Password *</label>
            <div className="relative">
              <input
                type={showPw ? 'text' : 'password'}
                value={createForm.password}
                onChange={e => setCreateForm(f => ({ ...f, password: e.target.value }))}
                className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-300 pr-16"
                placeholder="Min. 6 characters"
              />
              <button
                type="button"
                onClick={() => setShowPw(v => !v)}
                className="absolute right-2 top-1/2 -translate-y-1/2 text-xs text-slate-500 hover:text-slate-700"
              >{showPw ? 'Hide' : 'Show'}</button>
            </div>
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Role *</label>
            <select
              value={createForm.role}
              onChange={e => setCreateForm(f => ({ ...f, role: e.target.value }))}
              className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-300"
            >
              {assignableRoles.map(r => (
                <option key={r.value} value={r.value}>{r.label}</option>
              ))}
            </select>
          </div>

          {createError && (
            <p className="text-sm text-red-600">{createError}</p>
          )}

          <div className="flex gap-3 pt-2">
            <button
              onClick={handleCreate}
              disabled={creating}
              className="flex-1 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50 transition"
            >{creating ? 'Creating…' : 'Create User'}</button>
            <button
              onClick={() => setCreateOpen(false)}
              className="flex-1 py-2 border border-slate-200 rounded-lg text-sm text-slate-600 hover:bg-slate-50 transition"
            >Cancel</button>
          </div>
        </div>
      </Modal>

      {/* ── Edit modal ────────────────────────────────────────────────────────── */}
      <Modal isOpen={!!editTarget} onClose={() => setEditTarget(null)} title={`Edit — ${editTarget?.name}`}>
        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Full name *</label>
            <input
              value={editForm.name}
              onChange={e => setEditForm(f => ({ ...f, name: e.target.value }))}
              className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-300"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Email</label>
            <input
              type="email"
              value={editForm.email}
              onChange={e => setEditForm(f => ({ ...f, email: e.target.value }))}
              className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-300"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Role</label>
            <select
              value={editForm.role}
              onChange={e => setEditForm(f => ({ ...f, role: e.target.value }))}
              className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-300"
            >
              {assignableRoles.map(r => (
                <option key={r.value} value={r.value}>{r.label}</option>
              ))}
            </select>
          </div>
          <div className="flex items-center gap-3">
            <label className="text-sm font-medium text-slate-700">Status</label>
            <div className="flex gap-3">
              {[{ v: 1, label: 'Active' }, { v: 0, label: 'Inactive' }].map(opt => (
                <label key={opt.v} className="flex items-center gap-1.5 cursor-pointer text-sm text-slate-700">
                  <input
                    type="radio"
                    name="is_active"
                    checked={editForm.is_active === opt.v}
                    onChange={() => setEditForm(f => ({ ...f, is_active: opt.v }))}
                    className="accent-indigo-600"
                  />
                  {opt.label}
                </label>
              ))}
            </div>
          </div>

          {editError && <p className="text-sm text-red-600">{editError}</p>}

          <div className="flex gap-3 pt-2">
            <button
              onClick={handleEdit}
              disabled={saving}
              className="flex-1 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50 transition"
            >{saving ? 'Saving…' : 'Save Changes'}</button>
            <button
              onClick={() => setEditTarget(null)}
              className="flex-1 py-2 border border-slate-200 rounded-lg text-sm text-slate-600 hover:bg-slate-50 transition"
            >Cancel</button>
          </div>
        </div>
      </Modal>

      {/* ── Reset password modal ──────────────────────────────────────────────── */}
      <Modal isOpen={!!resetTarget} onClose={() => setResetTarget(null)} title={`Reset Password — ${resetTarget?.name}`}>
        <div className="space-y-4">
          <p className="text-sm text-slate-500">
            Enter a new password for <strong>{resetTarget?.name}</strong>. Their current session will be invalidated.
          </p>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">New password *</label>
            <input
              type="password"
              value={newPw}
              onChange={e => setNewPw(e.target.value)}
              className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-300"
              placeholder="Min. 6 characters"
            />
          </div>
          {resetError && <p className="text-sm text-red-600">{resetError}</p>}
          <div className="flex gap-3 pt-2">
            <button
              onClick={handleReset}
              disabled={resetting}
              className="flex-1 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50 transition"
            >{resetting ? 'Resetting…' : 'Reset Password'}</button>
            <button
              onClick={() => setResetTarget(null)}
              className="flex-1 py-2 border border-slate-200 rounded-lg text-sm text-slate-600 hover:bg-slate-50 transition"
            >Cancel</button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
