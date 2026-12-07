import { useState, useEffect } from 'react'
import { api } from '../lib/api'
import { getUser } from '../lib/auth'
import { OrgProfile, AppUser } from '../types'

type Tab = 'profile' | 'users'

export function SettingsPage() {
  const [tab, setTab] = useState<Tab>('profile')

  return (
    <div className="p-6">
      <h1 className="text-xl font-bold text-slate-800 mb-6">Settings</h1>

      <div className="flex gap-1 mb-6 border-b border-slate-200">
        {(['profile', 'users'] as Tab[]).map(t => (
          <button key={t} onClick={() => setTab(t)}
            className={`px-4 py-2 text-sm font-medium capitalize border-b-2 -mb-px transition-colors ${
              tab === t ? 'border-indigo-600 text-indigo-600' : 'border-transparent text-slate-500 hover:text-slate-700'
            }`}>
            {t === 'profile' ? 'Company Profile' : 'Users'}
          </button>
        ))}
      </div>

      {tab === 'profile' && <ProfileTab />}
      {tab === 'users'   && <UsersTab />}
    </div>
  )
}

// ── Profile ───────────────────────────────────────────────────────────────────

function ProfileTab() {
  const caller = getUser()
  const [profile, setProfile] = useState<OrgProfile | null>(null)
  const [editing, setEditing] = useState(false)
  const [orgName, setOrgName]   = useState('')
  const [address, setAddress]   = useState('')
  const [saving, setSaving]     = useState(false)

  useEffect(() => {
    api.get<OrgProfile>('/settings/profile').then(p => {
      setProfile(p)
      setOrgName(p.org_name)
      setAddress(p.branch_address || '')
    })
  }, [])

  async function handleSave() {
    setSaving(true)
    try {
      const updated = await api.patch<OrgProfile>('/settings/profile', {
        org_name: orgName,
        branch_address: address || null,
      })
      setProfile(updated)
      setEditing(false)
    } finally {
      setSaving(false)
    }
  }

  if (!profile) return <div className="text-slate-400">Loading…</div>

  const isOwner = caller?.role === 'owner' || caller?.role === 'accountant'

  return (
    <div className="max-w-2xl space-y-5">
      <div className="bg-white rounded-xl border border-slate-100 p-5 shadow-sm">
        <div className="flex items-center justify-between mb-4">
          <div className="text-sm font-semibold text-slate-700">Company Profile</div>
          {isOwner && !editing && (
            <button onClick={() => setEditing(true)}
              className="text-indigo-600 text-sm font-medium hover:text-indigo-800">Edit</button>
          )}
        </div>
        <div className="space-y-3 text-sm">
          <Field label="Organisation Name">
            {editing
              ? <input value={orgName} onChange={e => setOrgName(e.target.value)}
                  className="border border-slate-300 rounded-lg px-3 py-1.5 text-sm w-full" />
              : profile.org_name}
          </Field>
          <Field label="Legal Entity">{profile.legal_entity_name}</Field>
          <Field label="Entity Type"><span className="capitalize">{profile.entity_type}</span></Field>
          <Field label="PAN">{profile.pan || '—'}</Field>
          <Field label="GSTIN">{profile.gstin || '—'}</Field>
          <Field label="Trade Name">{profile.trade_name || '—'}</Field>
          <Field label="GST State Code">{profile.state_code || '—'}</Field>
          <Field label="Branch">{profile.branch_name} ({profile.branch_code})</Field>
          <Field label="Branch Address">
            {editing
              ? <textarea value={address} onChange={e => setAddress(e.target.value)} rows={2}
                  className="border border-slate-300 rounded-lg px-3 py-1.5 text-sm w-full" />
              : profile.branch_address || '—'}
          </Field>
        </div>
        {editing && (
          <div className="flex gap-3 mt-4">
            <button onClick={() => setEditing(false)}
              className="border border-slate-300 text-slate-700 px-4 py-2 rounded-lg text-sm">Cancel</button>
            <button onClick={handleSave} disabled={saving}
              className="bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50">
              {saving ? 'Saving…' : 'Save Changes'}
            </button>
          </div>
        )}
      </div>
    </div>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-3 gap-2">
      <span className="text-slate-500 col-span-1">{label}</span>
      <span className="text-slate-800 col-span-2">{children}</span>
    </div>
  )
}

// ── Users ─────────────────────────────────────────────────────────────────────

const ROLE_BADGE: Record<string, string> = {
  owner:          'bg-purple-100 text-purple-700',
  accountant:     'bg-blue-100 text-blue-700',
  branch_manager: 'bg-indigo-100 text-indigo-700',
  cashier:        'bg-green-100 text-green-700',
  stock_manager:  'bg-amber-100 text-amber-700',
  viewer:         'bg-slate-100 text-slate-600',
}

function UsersTab() {
  const caller = getUser()
  const [users, setUsers] = useState<AppUser[]>([])
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    setLoading(true)
    api.get<AppUser[]>('/settings/users')
      .then(data => setUsers(Array.isArray(data) ? data : []))
      .finally(() => setLoading(false))
  }, [])

  async function toggleUser(u: AppUser) {
    await api.patch(`/settings/users/${u.id}/toggle`, {})
    setUsers(prev => prev.map(x => x.id === u.id ? { ...x, is_active: x.is_active ? 0 : 1 } : x))
  }

  if (loading) return <div className="text-slate-400">Loading…</div>

  return (
    <div className="bg-white rounded-xl border border-slate-100 shadow-sm overflow-hidden max-w-3xl">
      <table className="w-full text-sm">
        <thead className="bg-slate-50 border-b border-slate-100">
          <tr>
            <th className="text-left px-4 py-3 font-medium text-slate-600">Name</th>
            <th className="text-left px-4 py-3 font-medium text-slate-600">Email</th>
            <th className="text-left px-4 py-3 font-medium text-slate-600">Role</th>
            <th className="text-center px-4 py-3 font-medium text-slate-600">Status</th>
            {caller?.role === 'owner' && <th className="px-4 py-3"></th>}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-50">
          {users.map(u => (
            <tr key={u.id} className={u.is_active ? '' : 'opacity-50'}>
              <td className="px-4 py-3 font-medium text-slate-800">{u.name}</td>
              <td className="px-4 py-3 text-slate-500">{u.email || '—'}</td>
              <td className="px-4 py-3">
                {u.role
                  ? <span className={`inline-block px-2 py-0.5 rounded-full text-xs font-medium capitalize ${ROLE_BADGE[u.role] || 'bg-slate-100 text-slate-600'}`}>
                      {u.role.replace('_', ' ')}
                    </span>
                  : <span className="text-slate-400 text-xs">No role</span>}
              </td>
              <td className="px-4 py-3 text-center">
                <span className={`inline-block px-2 py-0.5 rounded-full text-xs ${u.is_active ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-600'}`}>
                  {u.is_active ? 'Active' : 'Inactive'}
                </span>
              </td>
              {caller?.role === 'owner' && (
                <td className="px-4 py-3 text-right">
                  {u.id !== caller.user_id && (
                    <button onClick={() => toggleUser(u)}
                      className={`text-xs px-2 py-1 rounded ${u.is_active ? 'text-red-500 hover:text-red-700' : 'text-green-600 hover:text-green-800'}`}>
                      {u.is_active ? 'Disable' : 'Enable'}
                    </button>
                  )}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
