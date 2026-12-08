import { useState, type FormEvent } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../lib/api'
import { saveAuth } from '../lib/auth'

interface LoginResponse {
  access_token: string
  user_id: string
  name: string
  role: string
  org_id: string
  branch_id: string | null
}

export function LoginPage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const wasLocked = searchParams.get('locked') === '1'
  const [email, setEmail]       = useState('')
  const [password, setPassword] = useState('')
  const [error, setError]       = useState('')
  const [loading, setLoading]   = useState(false)
  const [showForgot, setShowForgot] = useState(false)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const res = await api.post<LoginResponse>('/auth/login', { email, password })
      saveAuth(res.access_token, {
        user_id: res.user_id,
        name:    res.name,
        role:    res.role,
        org_id:  res.org_id,
        branch_id: res.branch_id,
      })
      navigate('/dashboard')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 to-indigo-900 flex items-center justify-center p-4">
      <div className="w-full max-w-sm">
        {/* Logo */}
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-14 h-14 rounded-2xl bg-indigo-500 mb-4">
            <span className="text-white font-bold text-2xl">B</span>
          </div>
          <h1 className="text-white text-2xl font-bold">BIVAULT</h1>
          <p className="text-indigo-300 text-sm mt-1">Sign in to your account</p>
        </div>

        {/* Session-locked notice */}
        {wasLocked && (
          <div className="mb-4 px-4 py-3 rounded-xl bg-amber-500/20 border border-amber-400/40 text-amber-200 text-sm text-center">
            Session locked due to inactivity. Please sign in again.
          </div>
        )}

        {/* Card */}
        <form
          onSubmit={handleSubmit}
          className="bg-white rounded-2xl shadow-2xl p-8 space-y-5"
        >
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">
              Email
            </label>
            <input
              type="email"
              required
              autoFocus
              value={email}
              onChange={e => setEmail(e.target.value)}
              className="w-full px-3.5 py-2.5 border border-slate-200 rounded-lg text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent text-sm"
              placeholder="you@example.com"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">
              Password
            </label>
            <input
              type="password"
              required
              value={password}
              onChange={e => setPassword(e.target.value)}
              className="w-full px-3.5 py-2.5 border border-slate-200 rounded-lg text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent text-sm"
              placeholder="••••••••"
            />
          </div>

          {error && (
            <div className="bg-red-50 text-red-700 text-sm px-3.5 py-2.5 rounded-lg border border-red-200">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white font-semibold py-2.5 rounded-lg transition-colors text-sm"
          >
            {loading ? 'Signing in…' : 'Sign in'}
          </button>

          <div className="text-center pt-1">
            <button
              type="button"
              onClick={() => setShowForgot(v => !v)}
              className="text-sm text-indigo-500 hover:text-indigo-700 transition-colors"
            >
              Forgot password?
            </button>
            {showForgot && (
              <p className="mt-2 text-xs text-slate-500 leading-relaxed">
                Ask your <span className="font-medium text-slate-700">owner</span> or{' '}
                <span className="font-medium text-slate-700">accountant</span> to reset
                your password from the <span className="font-medium text-slate-700">Users</span> page.
              </p>
            )}
          </div>
        </form>

        <p className="text-center text-indigo-300/60 text-xs mt-6">
          BIVAULT v0.1 · Offline-first accounting & POS
        </p>
      </div>
    </div>
  )
}
